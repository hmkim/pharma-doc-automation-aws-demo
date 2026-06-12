# 시나리오 2: 보안 아키텍처 설계

## 핵심 원칙
**모든 서비스(Lambda, EC2 등)는 인터넷에 직접 노출되지 않아야 함**

---

## 1. 네트워크 구성

### VPC 설계
```
VPC: 10.0.0.0/16 (oo-poc-vpc)
├── Public Subnet (10.0.1.0/24, 10.0.2.0/24)
│   ├── NAT Gateway (아웃바운드 전용)
│   └── ALB (유일한 인터넷 진입점)
│
├── Private Subnet - App (10.0.10.0/24, 10.0.20.0/24)
│   ├── EC2 (Streamlit) — ALB 뒤에서만 접근 가능
│   └── Lambda Functions — VPC 연결
│
└── Private Subnet - Data (10.0.100.0/24, 10.0.200.0/24)
    └── (향후 RDS/ElastiCache 등)
```

### 인터넷 접근 통제
| 구성요소 | 위치 | 인터넷 노출 | 접근 방식 |
|----------|------|------------|-----------|
| ALB | Public Subnet | O (유일) | CloudFront + WAF 경유 |
| EC2 (Streamlit) | Private Subnet | X | ALB → EC2 (SG 제한) |
| Lambda | Private Subnet | X | VPC 내부 실행 |
| NAT Gateway | Public Subnet | 아웃바운드만 | Lambda/EC2 외부 API 호출용 |

---

## 2. VPC Endpoints (Private Link)

Lambda/EC2가 Private Subnet에 있으므로, AWS 서비스 호출 시 VPC Endpoint 사용:

| 서비스 | Endpoint 유형 | 용도 |
|--------|--------------|------|
| S3 | Gateway | 문서 업로드/다운로드 |
| Bedrock Runtime | Interface | Claude API 호출 |
| SageMaker Runtime | Interface | Upstage OCR 엔드포인트 호출 |
| Step Functions | Interface | 워크플로우 실행 |
| DynamoDB | Gateway | 처리 상태 관리 |
| CloudWatch Logs | Interface | 로깅 |
| SNS | Interface | 알림 |

→ **인터넷(NAT GW) 경유 없이 AWS 백본 네트워크로 통신**

---

## 3. 진입점 보안

### CloudFront + WAF → ALB → EC2 (Streamlit)
```
사용자 → CloudFront (HTTPS) → WAF → ALB (Private) → EC2 (Private Subnet)
```

- **CloudFront**: HTTPS 강제, 커스텀 도메인, 캐싱
- **WAF**: IP 화이트리스트 (OO제약 사무실 IP), Rate Limiting, SQL Injection/XSS 방어
- **ALB**: Private Subnet 가능 (CloudFront Origin으로만 접근)
  - Security Group: CloudFront managed prefix list만 허용
- **EC2**: Security Group에서 ALB SG만 인바운드 허용

### API Gateway (REST API 제공 시)
```
외부 시스템 → API Gateway (+ API Key/IAM Auth) → Lambda (Private Subnet)
```

- API Gateway는 AWS 관리형이므로 VPC 내부에 위치하지 않음
- Lambda는 Private Subnet에서 실행
- 인증: API Key + IAM 또는 Cognito Authorizer

---

## 4. Security Groups

### SG-ALB
```
Inbound:  443/tcp from CloudFront Managed Prefix List
Outbound: 8502/tcp to SG-EC2
```

### SG-EC2 (Streamlit)
```
Inbound:  8502/tcp from SG-ALB only
Outbound: 443/tcp to VPC Endpoints (SG-VPCE)
          443/tcp to NAT Gateway (fallback)
```

### SG-Lambda
```
Inbound:  None (Lambda는 인바운드 불필요)
Outbound: 443/tcp to VPC Endpoints (SG-VPCE)
```

### SG-VPCE (VPC Endpoints)
```
Inbound:  443/tcp from SG-EC2, SG-Lambda
Outbound: All (AWS 서비스 응답)
```

---

## 5. IAM 최소 권한

### Lambda Execution Role
```json
{
  "Effect": "Allow",
  "Action": [
    "s3:GetObject",
    "s3:PutObject"
  ],
  "Resource": "arn:aws:s3:::oo-pharm-poc-documents/*"
}
{
  "Effect": "Allow",
  "Action": "bedrock:InvokeModel",
  "Resource": "arn:aws:bedrock:us-east-1::foundation-model/anthropic.*"
}
{
  "Effect": "Allow",
  "Action": "sagemaker:InvokeEndpoint",
  "Resource": "arn:aws:sagemaker:us-east-1:123456789012:endpoint/Endpoint-Document-OCR-1"
}
```

### EC2 Instance Role
```json
{
  "Effect": "Allow",
  "Action": [
    "s3:GetObject",
    "s3:PutObject",
    "s3:ListBucket"
  ],
  "Resource": [
    "arn:aws:s3:::oo-pharm-poc-documents",
    "arn:aws:s3:::oo-pharm-poc-documents/*"
  ]
}
{
  "Effect": "Allow",
  "Action": "bedrock:InvokeModel",
  "Resource": "arn:aws:bedrock:us-east-1::foundation-model/anthropic.*"
}
```

---

## 6. 데이터 보안

| 항목 | 방안 |
|------|------|
| 전송 중 암호화 | TLS 1.2+ (CloudFront, ALB, VPC Endpoints 모두 HTTPS) |
| 저장 시 암호화 | S3 SSE-KMS (CMK), EBS 암호화 |
| 로그 | CloudTrail (API 감사), VPC Flow Logs (네트워크 감사) |
| 비밀 관리 | Secrets Manager (API 키 등) |
| 접근 제어 | IAM 최소 권한 + 리소스 기반 정책 |

---

## 7. 현재 데모 vs 프로덕션 차이

| 항목 | 현재 데모 | 프로덕션 |
|------|----------|----------|
| EC2 | Public IP 직접 접근 | Private Subnet + ALB + CloudFront |
| Lambda | N/A (로컬 실행) | VPC Private Subnet + VPC Endpoints |
| Bedrock | 인터넷 경유 | VPC Endpoint (PrivateLink) |
| SageMaker | 인터넷 경유 | VPC Endpoint (PrivateLink) |
| 인증 | 없음 | WAF IP 화이트리스트 + Cognito |
| 암호화 | 없음 | KMS + TLS |
