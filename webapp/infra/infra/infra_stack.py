"""CDK Stack: ECS Fargate + ALB + CloudFront + S3 + WAF + Cognito.

Architecture:
  CloudFront (HTTPS + WAF) → S3 (React SPA)
  CloudFront /api/* → ALB (restricted to CloudFront IPs) → ECS Fargate (FastAPI)
  Fargate → Bedrock (Claude + BDA) + S3 (session storage)

Security:
  - ALB restricted to CloudFront managed prefix list
  - X-Origin-Verify custom header for defense-in-depth
  - Cognito JWT enforced on all API endpoints (FastAPI middleware)
  - CORS restricted to CloudFront domain
  - WAF with rate limiting + managed rule sets
"""
from aws_cdk import (
    Stack,
    RemovalPolicy,
    CfnOutput,
    Duration,
    aws_s3 as s3,
    aws_s3_deployment as s3deploy,
    aws_cloudfront as cloudfront,
    aws_cloudfront_origins as origins,
    aws_wafv2 as wafv2,
    aws_cognito as cognito,
    aws_ec2 as ec2,
    aws_ecs as ecs,
    aws_ecs_patterns as ecs_patterns,
    aws_iam as iam,
    aws_logs as logs,
    aws_elasticloadbalancingv2 as elbv2,
    aws_ssm as ssm,
)
from constructs import Construct

ORIGIN_VERIFY_HEADER = "X-Origin-Verify"


class InfraStack(Stack):

    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        # ── CDK Context: SageMaker Upstage Document Parse ──
        # Usage:
        #   No SageMaker (Task 1 only):  cdk deploy PharmaDocAutomationStack
        #   Same-account endpoint:       cdk deploy -c sagemaker_endpoint=<name>
        #   Cross-account endpoint:      cdk deploy -c sagemaker_endpoint=<name> -c sagemaker_account_id=<id>
        sagemaker_endpoint = self.node.try_get_context("sagemaker_endpoint") or ""
        sagemaker_account_id = self.node.try_get_context("sagemaker_account_id") or ""

        # ── Origin Verify Secret (stable across deploys) ──
        # Read from SSM if it exists; seed it on first deploy.
        # To rotate: update the SSM parameter value and redeploy.
        SSM_PARAM_NAME = "/pharma-doc-automation/origin-verify-secret"
        origin_secret_param = ssm.StringParameter.from_string_parameter_name(
            self, "OriginVerifySecret", SSM_PARAM_NAME,
        )
        origin_verify_secret = origin_secret_param.string_value

        # ── Cognito User Pool ──
        user_pool = cognito.UserPool(
            self, "UserPool",
            user_pool_name="pharma-doc-automation-users",
            self_sign_up_enabled=False,
            sign_in_aliases=cognito.SignInAliases(email=True),
            auto_verify=cognito.AutoVerifiedAttrs(email=True),
            password_policy=cognito.PasswordPolicy(
                min_length=8,
                require_lowercase=True,
                require_uppercase=True,
                require_digits=True,
                require_symbols=False,
            ),
            removal_policy=RemovalPolicy.DESTROY,
        )

        user_pool_client = user_pool.add_client(
            "WebAppClient",
            auth_flows=cognito.AuthFlow(
                user_srp=True,
                user_password=True,
            ),
            id_token_validity=Duration.hours(8),
            access_token_validity=Duration.hours(8),
        )

        # ── S3 Bucket for sessions ──
        session_bucket = s3.Bucket(
            self, "SessionBucket",
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            removal_policy=RemovalPolicy.DESTROY,
            auto_delete_objects=True,
            encryption=s3.BucketEncryption.S3_MANAGED,
            lifecycle_rules=[
                s3.LifecycleRule(expiration=Duration.days(1)),
            ],
            # CORS will be updated after CloudFront domain is known
        )

        # ── VPC ──
        vpc = ec2.Vpc(
            self, "Vpc",
            max_azs=2,
            nat_gateways=1,
        )

        # ── ECS Cluster ──
        cluster = ecs.Cluster(
            self, "Cluster",
            vpc=vpc,
            cluster_name="pharma-doc-automation",
        )

        # ── ALB Security Group — restricted to CloudFront IPs only ──
        alb_sg = ec2.SecurityGroup(
            self, "AlbSecurityGroup",
            vpc=vpc,
            description="ALB - allow only CloudFront managed prefix list",
            allow_all_outbound=True,
        )
        # Use AWS-managed prefix list for CloudFront (com.amazonaws.global.cloudfront.origin-facing)
        alb_sg.add_ingress_rule(
            peer=ec2.Peer.prefix_list("pl-3b927c52"),  # CloudFront prefix list (us-east-1)
            connection=ec2.Port.tcp(80),
            description="Allow HTTP from CloudFront only",
        )

        # ── Fargate Service with ALB ──
        fargate_service = ecs_patterns.ApplicationLoadBalancedFargateService(
            self, "FargateService",
            cluster=cluster,
            cpu=1024,
            memory_limit_mib=3072,
            desired_count=1,
            task_image_options=ecs_patterns.ApplicationLoadBalancedTaskImageOptions(
                image=ecs.ContainerImage.from_asset(
                    "../backend",
                    file="Dockerfile.fargate",
                ),
                container_port=8000,
                environment={
                    "DEPLOYMENT_ENV": "fargate",
                    "S3_SESSION_BUCKET": session_bucket.bucket_name,
                    "COGNITO_USER_POOL_ID": user_pool.user_pool_id,
                    "COGNITO_CLIENT_ID": user_pool_client.user_pool_client_id,
                    "BEDROCK_REGION": "us-east-1",
                    "BDA_REGION": "us-east-1",
                    "origin_verify_secret": origin_verify_secret,
                    **({"UPSTAGE_DOCPARSE_ENDPOINT": sagemaker_endpoint} if sagemaker_endpoint else {}),
                    **(
                        {"UPSTAGE_OCR_ROLE_ARN": f"arn:aws:iam::{sagemaker_account_id}:role/SageMakerCrossAccountInvoke"}
                        if sagemaker_account_id else {}
                    ),
                },
                log_driver=ecs.LogDrivers.aws_logs(
                    stream_prefix="pharma-doc",
                    log_retention=logs.RetentionDays.ONE_WEEK,
                ),
            ),
            public_load_balancer=True,
            open_listener=False,  # Don't auto-create open SG rules
            assign_public_ip=False,
        )

        # Override the ALB security group — replace auto-generated open SG
        alb = fargate_service.load_balancer
        # Add our restricted SG to the ALB
        alb_cfn = alb.node.default_child
        alb_cfn.add_property_override("SecurityGroups", [alb_sg.security_group_id])

        # Allow ALB SG to reach Fargate tasks
        fargate_service.service.connections.allow_from(
            alb_sg, ec2.Port.tcp(8000), "ALB to Fargate",
        )

        # Health check — generous thresholds to survive long-running pipelines
        # that may temporarily spike CPU/memory (e.g. Claude LLM calls, PDF parsing)
        fargate_service.target_group.configure_health_check(
            path="/api/health",
            healthy_http_codes="200",
            interval=Duration.seconds(30),
            timeout=Duration.seconds(10),
            unhealthy_threshold_count=5,  # 5 consecutive failures ≈ 2.5min before replacement
        )

        # ALB idle timeout for SSE (5 min)
        alb.set_attribute("idle_timeout.timeout_seconds", "300")
        fargate_service.target_group.set_attribute(
            "deregistration_delay.timeout_seconds", "30",
        )

        # Grant Fargate access to session bucket
        session_bucket.grant_read_write(fargate_service.task_definition.task_role)

        # Grant Fargate access to Bedrock (Claude + BDA)
        fargate_service.task_definition.task_role.add_to_principal_policy(
            iam.PolicyStatement(
                actions=[
                    "bedrock:InvokeModel",
                    "bedrock:InvokeModelWithResponseStream",
                ],
                resources=[
                    # Foundation models (any region for cross-region inference)
                    "arn:aws:bedrock:*::foundation-model/anthropic.claude-*",
                    "arn:aws:bedrock:*::foundation-model/us.anthropic.claude-*",
                    # Cross-region inference profiles
                    f"arn:aws:bedrock:*:{self.account}:inference-profile/us.anthropic.claude-*",
                ],
            )
        )
        fargate_service.task_definition.task_role.add_to_principal_policy(
            iam.PolicyStatement(
                actions=[
                    "bedrock:InvokeDataAutomationAsync",
                    "bedrock:GetDataAutomationStatus",
                    "bedrock:GetDataAutomationProject",
                    "bedrock:ListDataAutomationProjects",
                ],
                resources=["*"],  # BDA project ARNs are dynamic
            )
        )
        fargate_service.task_definition.task_role.add_to_principal_policy(
            iam.PolicyStatement(
                actions=["sts:GetCallerIdentity"],
                resources=["*"],
            )
        )
        # SageMaker endpoint access (Upstage Document Parse)
        if sagemaker_account_id:
            fargate_service.task_definition.task_role.add_to_principal_policy(
                iam.PolicyStatement(
                    actions=["sts:AssumeRole"],
                    resources=[f"arn:aws:iam::{sagemaker_account_id}:role/SageMakerCrossAccountInvoke"],
                )
            )
        elif sagemaker_endpoint:
            fargate_service.task_definition.task_role.add_to_principal_policy(
                iam.PolicyStatement(
                    actions=["sagemaker:InvokeEndpoint"],
                    resources=[f"arn:aws:sagemaker:{self.region}:{self.account}:endpoint/{sagemaker_endpoint}"],
                )
            )

        # ── S3 Bucket for frontend ──
        site_bucket = s3.Bucket(
            self, "FrontendBucket",
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            removal_policy=RemovalPolicy.DESTROY,
            auto_delete_objects=True,
            encryption=s3.BucketEncryption.S3_MANAGED,
        )

        # ── WAF WebACL (CloudFront scope = us-east-1) ──
        waf_acl = wafv2.CfnWebACL(
            self, "WebACL",
            scope="CLOUDFRONT",
            default_action=wafv2.CfnWebACL.DefaultActionProperty(allow={}),
            visibility_config=wafv2.CfnWebACL.VisibilityConfigProperty(
                cloud_watch_metrics_enabled=True,
                metric_name="PharmaDocAutomationWAF",
                sampled_requests_enabled=True,
            ),
            rules=[
                wafv2.CfnWebACL.RuleProperty(
                    name="RateLimit",
                    priority=1,
                    action=wafv2.CfnWebACL.RuleActionProperty(block={}),
                    statement=wafv2.CfnWebACL.StatementProperty(
                        rate_based_statement=wafv2.CfnWebACL.RateBasedStatementProperty(
                            limit=500,  # Tighter for demo
                            aggregate_key_type="IP",
                        ),
                    ),
                    visibility_config=wafv2.CfnWebACL.VisibilityConfigProperty(
                        cloud_watch_metrics_enabled=True,
                        metric_name="RateLimit",
                        sampled_requests_enabled=True,
                    ),
                ),
                wafv2.CfnWebACL.RuleProperty(
                    name="AWSManagedRulesCommon",
                    priority=2,
                    override_action=wafv2.CfnWebACL.OverrideActionProperty(none={}),
                    statement=wafv2.CfnWebACL.StatementProperty(
                        managed_rule_group_statement=wafv2.CfnWebACL.ManagedRuleGroupStatementProperty(
                            vendor_name="AWS",
                            name="AWSManagedRulesCommonRuleSet",
                            excluded_rules=[
                                # Exclude body size check — file uploads exceed 8KB default
                                wafv2.CfnWebACL.ExcludedRuleProperty(name="SizeRestrictions_BODY"),
                                # Exclude cross-site scripting body check — multipart uploads trigger false positives
                                wafv2.CfnWebACL.ExcludedRuleProperty(name="CrossSiteScripting_BODY"),
                                # Exclude NoUserAgent — health check probes may lack User-Agent
                                wafv2.CfnWebACL.ExcludedRuleProperty(name="NoUserAgent_HEADER"),
                            ],
                        ),
                    ),
                    visibility_config=wafv2.CfnWebACL.VisibilityConfigProperty(
                        cloud_watch_metrics_enabled=True,
                        metric_name="AWSCommonRules",
                        sampled_requests_enabled=True,
                    ),
                ),
                wafv2.CfnWebACL.RuleProperty(
                    name="AWSManagedRulesBadInputs",
                    priority=3,
                    override_action=wafv2.CfnWebACL.OverrideActionProperty(none={}),
                    statement=wafv2.CfnWebACL.StatementProperty(
                        managed_rule_group_statement=wafv2.CfnWebACL.ManagedRuleGroupStatementProperty(
                            vendor_name="AWS",
                            name="AWSManagedRulesKnownBadInputsRuleSet",
                        ),
                    ),
                    visibility_config=wafv2.CfnWebACL.VisibilityConfigProperty(
                        cloud_watch_metrics_enabled=True,
                        metric_name="AWSBadInputs",
                        sampled_requests_enabled=True,
                    ),
                ),
            ],
        )

        # ── CloudFront Distribution ──
        oac = cloudfront.S3OriginAccessControl(
            self, "OAC",
            signing=cloudfront.Signing.SIGV4_ALWAYS,
        )

        # ALB origin with custom verify header (defense-in-depth)
        # read_timeout=60s (max without quota request); SSE keepalive pings every 15s
        # prevent CloudFront from dropping idle connections during long pipelines
        alb_origin = origins.HttpOrigin(
            alb.load_balancer_dns_name,
            protocol_policy=cloudfront.OriginProtocolPolicy.HTTP_ONLY,
            custom_headers={ORIGIN_VERIFY_HEADER: origin_verify_secret},
            read_timeout=Duration.seconds(60),
        )

        distribution = cloudfront.Distribution(
            self, "Distribution",
            default_behavior=cloudfront.BehaviorOptions(
                origin=origins.S3BucketOrigin.with_origin_access_control(
                    site_bucket,
                    origin_access_control=oac,
                ),
                viewer_protocol_policy=cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
                cache_policy=cloudfront.CachePolicy.CACHING_OPTIMIZED,
                response_headers_policy=cloudfront.ResponseHeadersPolicy(
                    self, "SecurityHeaders",
                    security_headers_behavior=cloudfront.ResponseSecurityHeadersBehavior(
                        content_type_options=cloudfront.ResponseHeadersContentTypeOptions(
                            override=True,
                        ),
                        frame_options=cloudfront.ResponseHeadersFrameOptions(
                            frame_option=cloudfront.HeadersFrameOption.DENY,
                            override=True,
                        ),
                        strict_transport_security=cloudfront.ResponseHeadersStrictTransportSecurity(
                            access_control_max_age=Duration.seconds(63072000),
                            include_subdomains=True,
                            override=True,
                        ),
                        xss_protection=cloudfront.ResponseHeadersXSSProtection(
                            protection=True,
                            mode_block=True,
                            override=True,
                        ),
                    ),
                ),
            ),
            additional_behaviors={
                "/api/*": cloudfront.BehaviorOptions(
                    origin=alb_origin,
                    viewer_protocol_policy=cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
                    allowed_methods=cloudfront.AllowedMethods.ALLOW_ALL,
                    cache_policy=cloudfront.CachePolicy.CACHING_DISABLED,
                    origin_request_policy=cloudfront.OriginRequestPolicy.ALL_VIEWER_EXCEPT_HOST_HEADER,
                ),
            },
            default_root_object="index.html",
            error_responses=[
                cloudfront.ErrorResponse(
                    http_status=403,
                    response_http_status=200,
                    response_page_path="/index.html",
                    ttl=Duration.seconds(0),
                ),
                cloudfront.ErrorResponse(
                    http_status=404,
                    response_http_status=200,
                    response_page_path="/index.html",
                    ttl=Duration.seconds(0),
                ),
            ],
            web_acl_id=waf_acl.attr_arn,
        )

        # Now that we have CloudFront domain, update Fargate env with ALLOWED_ORIGINS
        cf_domain = f"https://{distribution.distribution_domain_name}"
        task_def = fargate_service.task_definition.default_container
        task_def.add_environment("ALLOWED_ORIGINS", cf_domain)

        # ── Deploy frontend to S3 ──
        s3deploy.BucketDeployment(
            self, "DeployFrontend",
            sources=[s3deploy.Source.asset("../frontend/dist")],
            destination_bucket=site_bucket,
            distribution=distribution,
            distribution_paths=["/*"],
        )

        # ── Outputs ──
        CfnOutput(self, "CloudFrontURL",
                  value=cf_domain,
                  description="Demo URL (CloudFront)")
        CfnOutput(self, "ALBUrl",
                  value=f"http://{alb.load_balancer_dns_name}",
                  description="ALB URL (restricted to CloudFront)")
        CfnOutput(self, "FrontendBucketName",
                  value=site_bucket.bucket_name)
        CfnOutput(self, "SessionBucketName",
                  value=session_bucket.bucket_name)
        CfnOutput(self, "UserPoolId",
                  value=user_pool.user_pool_id)
        CfnOutput(self, "UserPoolClientId",
                  value=user_pool_client.user_pool_client_id)
        CfnOutput(self, "WAFWebACLArn",
                  value=waf_acl.attr_arn)
        CfnOutput(self, "ECSClusterName",
                  value=cluster.cluster_name)
        CfnOutput(self, "ECSServiceName",
                  value=fargate_service.service.service_name)
