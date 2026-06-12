# 배포 가이드 — AI 기반 제약 문서 자동화 데모

> 작성일: 2026-04-22  
> 대상: AWS 계정에 본 데모를 배포하려는 엔지니어

---

## 목차

1. [사전 요구사항](#1-사전-요구사항)
2. [프로젝트 구조](#2-프로젝트-구조)
3. [환경 변수 설정](#3-환경-변수-설정)
4. [로컬 개발 환경 실행](#4-로컬-개발-환경-실행)
5. [AWS 배포 (CDK)](#5-aws-배포-cdk)
6. [배포 후 확인](#6-배포-후-확인)
7. [SageMaker 엔드포인트 설정](#7-sagemaker-엔드포인트-설정)
8. [Cognito 사용자 생성](#8-cognito-사용자-생성)
9. [운영 관리](#9-운영-관리)
10. [문제 해결](#10-문제-해결)

---

## 1. 사전 요구사항

### 1.1 로컬 머신

| 도구 | 최소 버전 | 확인 명령 |
|------|---------|---------|
| **Python** | 3.11+ | `python3 --version` |
| **Node.js** | 18+ | `node --version` |
| **npm** | 9+ | `npm --version` |
| **AWS CLI** | 2.x | `aws --version` |
| **AWS CDK** | 2.245+ | `cdk --version` |
| **Docker** | 20+ | `docker --version` |

### 1.2 AWS 계정

- **Amazon Bedrock** 모델 접근 권한 활성화 (us-east-1 리전)
  - Claude Sonnet (`anthropic.claude-sonnet-4-6`) 모델 활성화 필요
  - Bedrock 콘솔 → Model access → Request access
- **SageMaker** — Upstage Document Parse 엔드포인트 (별도 구성, 섹션 7 참조)
- **IAM 권한** — CDK 배포를 위한 `AdministratorAccess` 또는 동등 권한

### 1.3 AWS CLI 프로필 설정

```bash
aws configure
# AWS Access Key ID: <YOUR_ACCESS_KEY>
# AWS Secret Access Key: <YOUR_SECRET_KEY>
# Default region name: us-east-1
# Default output format: json

# 계정 ID 확인
aws sts get-caller-identity --query Account --output text
```

---

## 2. 프로젝트 구조

```
pharma-ai-doc-automation-demo/
├── webapp/
│   ├── backend/              # FastAPI 백엔드 (Python 3.11)
│   │   ├── main.py           # FastAPI 앱 엔트리포인트
│   │   ├── config.py         # 환경변수 기반 설정
│   │   ├── requirements.txt  # Python 패키지 목록
│   │   ├── Dockerfile.fargate # Fargate용 Docker 이미지
│   │   ├── auth/             # Cognito JWT 인증
│   │   ├── routers/          # API 라우터 (업로드, 실행, SSE, 다운로드)
│   │   ├── pipelines/        # 과업별 파이프라인 (impurity, process_flow, stability)
│   │   ├── services/         # 개별 서비스 (Bedrock, Upstage, Word 생성 등)
│   │   └── tests/            # pytest 테스트 (31개)
│   ├── frontend/             # React SPA (TypeScript + Vite + Tailwind v4)
│   │   ├── package.json
│   │   ├── .env.example      # 환경변수 템플릿 (복사하여 .env 생성)
│   │   └── src/
│   └── infra/                # AWS CDK 인프라 코드 (Python)
│       ├── app.py            # CDK 앱 엔트리포인트
│       ├── infra/infra_stack.py  # 전체 인프라 스택 정의
│       └── requirements.txt  # CDK 패키지 목록
└── docs/                     # 문서
```

---

## 3. 환경 변수 설정

### 3.1 프론트엔드 (.env)

CDK 배포 후 생성되는 Cognito 값으로 설정합니다.

```bash
cd webapp/frontend

# .env.example을 복사하여 .env, .env.production 생성
cp .env.example .env
cp .env.example .env.production
```

`.env` 및 `.env.production` 파일 내용:
```env
VITE_COGNITO_POOL_ID=us-east-1_XXXXXXXXX      # CDK 배포 출력값 (UserPoolId)
VITE_COGNITO_CLIENT_ID=your-cognito-client-id  # CDK 배포 출력값 (UserPoolClientId)
```

> **주의:** 이 값은 CDK 첫 배포 후에 확인할 수 있습니다. 섹션 5.3을 참조하세요.

### 3.2 백엔드 환경 변수

백엔드는 모든 설정을 환경 변수로 관리합니다. 로컬 실행 시 아래 변수를 설정합니다:

| 변수 | 필수 | 기본값 | 설명 |
|------|------|--------|------|
| `DEPLOYMENT_ENV` | 아니오 | `local` | `local` / `fargate` |
| `BEDROCK_REGION` | 아니오 | `us-east-1` | Bedrock Claude 리전 |
| `BEDROCK_MODEL_ID` | 아니오 | `us.anthropic.claude-sonnet-4-6` | Bedrock 모델 ID |
| `UPSTAGE_DOCPARSE_ENDPOINT` | 예* | `""` | SageMaker 문서 인식 엔드포인트명 |
| `UPSTAGE_DOCPARSE_ROLE_ARN` | 예* | `""` | Cross-account IAM Role ARN |
| `COGNITO_USER_POOL_ID` | 예** | `""` | Cognito User Pool ID |
| `COGNITO_CLIENT_ID` | 예** | `""` | Cognito Client ID |
| `S3_SESSION_BUCKET` | 예** | `""` | 세션 파일 저장 S3 버킷명 |
| `ALLOWED_ORIGINS` | 아니오 | `""` | CORS 허용 도메인 (쉼표 구분) |

> *: 과업2, 3 (스캔 PDF 처리) 사용 시 필수  
> **: Fargate 배포 시 필수 (CDK가 자동 주입)

---

## 4. 로컬 개발 환경 실행

### 4.1 백엔드 설치 및 실행

```bash
# 1. Python 가상환경 생성 (권장)
cd webapp/backend
python3 -m venv .venv
source .venv/bin/activate

# 2. 패키지 설치
pip install -r requirements.txt

# 3. 서버 실행 (프로젝트 루트에서)
cd /path/to/pharma-ai-doc-automation-demo
python -m uvicorn webapp.backend.main:app --host 0.0.0.0 --port 8000 --reload
```

로컬 모드에서는:
- 인증이 비활성화됩니다 (Cognito 불필요)
- 세션 파일이 로컬 파일시스템(`/tmp/structure-extractor-sessions`)에 저장됩니다
- 프론트엔드 빌드 파일(`dist/`)이 있으면 자동으로 서빙됩니다

### 4.2 프론트엔드 빌드

```bash
cd webapp/frontend

# 1. 패키지 설치
npm install

# 2-A. 개발 서버 (HMR, http://localhost:5173)
npm run dev

# 2-B. 프로덕션 빌드 (dist/ 폴더에 생성)
npm run build
```

> **개발 서버 사용 시:** Vite가 `/api/*` 요청을 `localhost:8000`으로 프록시합니다.  
> **프로덕션 빌드 시:** `npm run build` 후 백엔드가 `dist/` 를 직접 서빙합니다.

### 4.3 로컬에서 전체 앱 확인

```bash
# 1. 프론트엔드 빌드
cd webapp/frontend && npm run build

# 2. 백엔드 실행 (프론트엔드 빌드 파일도 함께 서빙)
cd /path/to/pharma-ai-doc-automation-demo
python -m uvicorn webapp.backend.main:app --host 0.0.0.0 --port 8000

# 3. 브라우저에서 http://localhost:8000 접속
```

### 4.4 테스트 실행

```bash
# 전체 테스트 (단위 테스트만)
python -m pytest webapp/backend/tests/ -v -m "not integration"

# 통합 테스트 포함 (AWS 자격 증명 + SageMaker 엔드포인트 필요)
python -m pytest webapp/backend/tests/ -v
```

---

## 5. AWS 배포 (CDK)

### 5.1 사전 준비

```bash
# 1. CDK 설치 (전역)
npm install -g aws-cdk

# 2. CDK Python 패키지 설치
cd webapp/infra
pip install -r requirements.txt

# 3. CDK Bootstrap (계정당 최초 1회만)
export CDK_DEFAULT_ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
cdk bootstrap aws://$CDK_DEFAULT_ACCOUNT/us-east-1
```

### 5.2 SageMaker Cross-Account 설정 (선택)

Upstage Document Parse를 사용하는 경우, `infra_stack.py`에서 marketplace 계정 ID를 설정합니다:

```python
# webapp/infra/infra/infra_stack.py 142행, 221행
# <MARKETPLACE_ACCOUNT_ID>를 실제 SageMaker Marketplace 계정 ID로 교체
"UPSTAGE_OCR_ROLE_ARN": "arn:aws:iam::<MARKETPLACE_ACCOUNT_ID>:role/SageMakerCrossAccountInvoke",
```

### 5.3 SSM Parameter 생성 (최초 1회)

Origin-Verify 시크릿을 SSM에 저장합니다:

```bash
# 시크릿 값 생성 및 SSM에 저장
aws ssm put-parameter \
  --name "/pharma-doc-automation/origin-verify-secret" \
  --value "$(openssl rand -hex 32)" \
  --type "String" \
  --region us-east-1
```

### 5.4 배포 실행

```bash
# 1. 프론트엔드 빌드 (CDK가 dist/를 S3에 업로드)
cd webapp/frontend
npm install && npm run build

# 2. CDK 배포
cd ../infra
export CDK_DEFAULT_ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
cdk deploy PharmaDocAutomationStack
```

배포 시간: 약 10-15분 (첫 배포 시 VPC, ALB, Fargate 등 생성)

### 5.5 배포 출력값 확인

배포 완료 후 터미널에 출력되는 값을 확인합니다:

```
Outputs:
PharmaDocAutomationStack.CloudFrontURL = https://d1234abcdef.cloudfront.net
PharmaDocAutomationStack.UserPoolId = us-east-1_AbCdEfGhI
PharmaDocAutomationStack.UserPoolClientId = 1a2b3c4d5e6f7g8h9i0j
PharmaDocAutomationStack.ALBEndpoint = http://Pharm-Fargate-XXXXX.us-east-1.elb.amazonaws.com
```

### 5.6 프론트엔드 Cognito 값 설정 및 재배포

CDK 출력값으로 프론트엔드 환경변수를 업데이트합니다:

```bash
# 1. .env.production에 실제 Cognito 값 설정
cd webapp/frontend
cat > .env.production << EOF
VITE_COGNITO_POOL_ID=us-east-1_AbCdEfGhI
VITE_COGNITO_CLIENT_ID=1a2b3c4d5e6f7g8h9i0j
EOF

# 2. 프론트엔드 재빌드
npm run build

# 3. CDK 재배포 (S3에 새 빌드 업로드)
cd ../infra
cdk deploy PharmaDocAutomationStack
```

> **참고:** 첫 배포에서는 Cognito 값을 알 수 없으므로, 반드시 이 재배포 과정이 필요합니다.

---

## 6. 배포 후 확인

### 6.1 접속 확인

```bash
# CloudFront URL로 접속 확인
curl -s -o /dev/null -w "%{http_code}" https://<YOUR_CLOUDFRONT_DOMAIN>/

# API 헬스체크
curl -s https://<YOUR_CLOUDFRONT_DOMAIN>/api/health
```

### 6.2 ECS 태스크 상태 확인

```bash
aws ecs list-tasks \
  --cluster PharmaDocAutomation \
  --service-name PharmaDocAutomationStack-FargateServiceXXXX \
  --region us-east-1

# 태스크 로그 확인
aws logs tail /ecs/pharma-doc --follow --region us-east-1
```

### 6.3 E2E 테스트

1. 브라우저에서 CloudFront URL 접속
2. Cognito 로그인 (섹션 8에서 생성한 사용자)
3. 과업1 선택 → 샘플 PDF + Word 업로드 → 실행 → 결과 확인

---

## 7. SageMaker 엔드포인트 설정

과업2, 3에서 스캔 PDF를 처리하려면 Upstage Document Parse 엔드포인트가 필요합니다.

### 7.1 SageMaker Marketplace 구독

1. [AWS Marketplace](https://aws.amazon.com/marketplace) 접속
2. "Upstage Document Parse" 검색 → 구독
3. SageMaker 콘솔에서 엔드포인트 생성

### 7.2 엔드포인트 구성

```bash
# 엔드포인트 이름을 CDK 환경변수에 추가
# webapp/infra/infra/infra_stack.py에서 environment 블록에 추가:
"UPSTAGE_DOCPARSE_ENDPOINT": "<your-sagemaker-endpoint-name>",
```

### 7.3 Cross-Account 구성 (선택)

SageMaker 엔드포인트가 다른 계정에 있는 경우:

1. 대상 계정에서 IAM Role 생성 (`SageMakerCrossAccountInvoke`)
2. Trust policy에 본 계정의 Fargate Task Role ARN 추가
3. `infra_stack.py`의 `<MARKETPLACE_ACCOUNT_ID>`를 대상 계정 ID로 교체

---

## 8. Cognito 사용자 생성

### 8.1 AWS CLI로 사용자 생성

```bash
USER_POOL_ID="<CDK 출력값의 UserPoolId>"

# 사용자 생성
aws cognito-idp admin-create-user \
  --user-pool-id $USER_POOL_ID \
  --username demo@example.com \
  --user-attributes Name=email,Value=demo@example.com \
  --temporary-password "TempPass123!" \
  --region us-east-1

# 비밀번호를 영구 설정 (선택)
aws cognito-idp admin-set-user-password \
  --user-pool-id $USER_POOL_ID \
  --username demo@example.com \
  --password "DemoPass123!" \
  --permanent \
  --region us-east-1
```

### 8.2 로그인

- CloudFront URL 접속 → 로그인 화면
- 이메일/비밀번호 입력
- 최초 로그인 시 임시 비밀번호 변경 화면이 나오면, 동일 비밀번호를 입력하면 자동 처리됩니다

---

## 9. 운영 관리

### 9.1 로그 확인

```bash
# ECS 서비스 로그 (실시간)
aws logs tail /ecs/pharma-doc --follow --region us-east-1

# 특정 시간대 로그
aws logs filter-log-events \
  --log-group-name /ecs/pharma-doc \
  --start-time $(date -d '1 hour ago' +%s000) \
  --region us-east-1
```

### 9.2 서비스 재시작

```bash
# ECS 서비스 강제 재배포 (새 태스크로 교체)
aws ecs update-service \
  --cluster PharmaDocAutomation \
  --service <service-name> \
  --force-new-deployment \
  --region us-east-1
```

### 9.3 스택 삭제

```bash
cd webapp/infra
cdk destroy PharmaDocAutomationStack
```

> **주의:** S3 버킷(세션, 프론트엔드)은 `RemovalPolicy.DESTROY`로 설정되어 있어 스택 삭제 시 함께 삭제됩니다.

### 9.4 비용 모니터링

| 서비스 | 모니터링 위치 |
|--------|------------|
| Bedrock | AWS Console → Bedrock → Model invocations |
| ECS Fargate | CloudWatch → Container Insights |
| SageMaker | SageMaker Console → Inference → Endpoints |
| 전체 비용 | AWS Billing → Cost Explorer |

---

## 10. 문제 해결

### 10.1 배포 실패

| 증상 | 원인 | 해결 |
|------|------|------|
| `CDK_DEFAULT_ACCOUNT not set` | 환경변수 미설정 | `export CDK_DEFAULT_ACCOUNT=$(aws sts get-caller-identity --query Account --output text)` |
| `SSM parameter not found` | Origin-Verify 시크릿 미생성 | 섹션 5.3의 SSM 파라미터 생성 실행 |
| `DockerBuildError` | Docker 미설치 또는 미실행 | Docker Desktop 실행 확인 |
| `Bedrock model access denied` | 모델 접근 권한 미활성화 | Bedrock 콘솔에서 Claude Sonnet 모델 활성화 |

### 10.2 런타임 에러

| 증상 | 원인 | 해결 |
|------|------|------|
| 로그인 실패 | Cognito 사용자 미생성 또는 비밀번호 만료 | 섹션 8 참조하여 사용자 재생성 |
| 과업 실행 중 500 에러 | Bedrock throttling 또는 SageMaker 엔드포인트 비활성 | CloudWatch 로그 확인, 엔드포인트 InService 상태 확인 |
| SSE 연결 끊김 | 네트워크 프록시/방화벽이 SSE 차단 | 직접 ALB 접속 테스트, CloudFront readTimeout 확인 |
| PDF 업로드 실패 | WAF body size 규칙 | presigned URL 방식 사용 확인 (50MB 이하) |
| 과업2, 3 OCR 실패 | SageMaker 엔드포인트 미설정 또는 비활성 | `UPSTAGE_DOCPARSE_ENDPOINT` 환경변수 및 엔드포인트 상태 확인 |

### 10.3 프론트엔드 이슈

| 증상 | 원인 | 해결 |
|------|------|------|
| 빈 화면 (403) | S3 배포 안 됨 또는 CloudFront 캐시 | `cdk deploy` 재실행, CloudFront 캐시 무효화 |
| 로그인 화면 루프 | .env의 Cognito 값이 잘못됨 | CDK 출력값 확인 후 `.env.production` 수정 → 재빌드 → 재배포 |
| API 404 | CloudFront /api/* 라우팅 미설정 | CDK 스택 정상 배포 확인 |

### 10.4 CloudFront 캐시 무효화

프론트엔드 업데이트 후 이전 버전이 보이는 경우:

```bash
DISTRIBUTION_ID=$(aws cloudfront list-distributions \
  --query "DistributionList.Items[?Comment=='PharmaDocAutomation'].Id" \
  --output text --region us-east-1)

aws cloudfront create-invalidation \
  --distribution-id $DISTRIBUTION_ID \
  --paths "/*"
```

---

## 부록: 주요 AWS 서비스 요약

| 서비스 | 역할 | 리전 |
|--------|------|------|
| **CloudFront** | CDN + HTTPS 엔드포인트 | 글로벌 (us-east-1 배포) |
| **WAF** | 웹 방화벽 (IP 제한, 공격 차단) | us-east-1 (CloudFront scope) |
| **ECS Fargate** | 백엔드 서버 (1 vCPU, 3 GB) | us-east-1 |
| **ALB** | 로드밸런서 (CloudFront → Fargate) | us-east-1 |
| **S3** | 프론트엔드 호스팅 + 세션 파일 저장 | us-east-1 |
| **Cognito** | 사용자 인증 (이메일 기반) | us-east-1 |
| **Bedrock** | AI 모델 호출 (Claude Sonnet) | us-east-1 |
| **SageMaker** | Upstage Document Parse 엔드포인트 | us-east-1 |
| **SSM Parameter Store** | Origin-Verify 시크릿 저장 | us-east-1 |
