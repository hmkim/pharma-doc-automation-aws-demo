#!/usr/bin/env python3
import os

import aws_cdk as cdk

from infra.infra_stack import InfraStack


app = cdk.App()
InfraStack(app, "PharmaDocAutomationStack",
    # WAF CloudFront scope requires us-east-1
    env=cdk.Environment(
        account=os.getenv("CDK_DEFAULT_ACCOUNT"),  # Set via: export CDK_DEFAULT_ACCOUNT=<your-account-id>
        region="us-east-1",
    ),
)

app.synth()
