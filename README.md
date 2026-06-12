# AI 기반 제약 문서 자동화 데모

제약 산업에서 발생하는 정형 문서 작업을 AI로 자동화하는 PoC(Proof of Concept) 웹 애플리케이션입니다.

## 데모 기능 (3가지 과업)

| 과업 | 입력 | 처리 | 출력 |
|------|------|------|------|
| **과업1 — 불순물 프로파일** | 불순물 분석 PDF + Word 템플릿 | 테이블/구조식 자동 추출 (PyMuPDF + Bedrock Claude) | 자동 작성된 Word 문서 |
| **과업2 — 공정흐름도** | 공정밸리데이션 PDF | 스캔 PDF OCR (Upstage) + 공정 데이터 추출 (Claude) | Mermaid 공정흐름도 + Word |
| **과업3 — 안정성 시험 해석** | 안정성 시험 PDF + Excel + Word 템플릿 | OCR + 데이터 추출 + 통계분석 + 사용기한 고찰 생성 | 테이블 채움 + 고찰 문단 Word |

## 아키텍처

```
사용자 브라우저
    │
    ▼
CloudFront (HTTPS) + WAF
    ├─ /* (default)  → S3 (React SPA)
    └─ /api/*        → ALB → ECS Fargate (FastAPI)
                               ├─ S3 Session Bucket
                               ├─ Bedrock Claude Sonnet (AI)
                               └─ SageMaker (Upstage Document Parse, 선택)
                     
Cognito User Pool ── JWT 인증
```

### 사용 AWS 서비스

| 서비스 | 역할 |
|--------|------|
| **CloudFront** | CDN + HTTPS 엔드포인트 |
| **WAF** | Rate limiting, 공격 차단 |
| **ECS Fargate** | FastAPI 백엔드 (1 vCPU, 3 GB) |
| **ALB** | 로드밸런서 (CloudFront 전용) |
| **S3** | 프론트엔드 호스팅 + 세션 파일 저장 |
| **Cognito** | 사용자 인증 (이메일 기반) |
| **Bedrock** | Claude Sonnet AI 모델 |
| **SageMaker** | Upstage Document Parse OCR (과업2, 3 사용, 선택) |

---

## 사전 요구사항

### 로컬 머신

| 도구 | 최소 버전 | 확인 명령 |
|------|---------|---------|
| Python | 3.11+ | `python3 --version` |
| Node.js | 18+ | `node --version` |
| npm | 9+ | `npm --version` |
| AWS CLI | 2.x | `aws --version` |
| AWS CDK | 2.245+ | `cdk --version` |
| Docker | 20+ | `docker --version` |

### AWS 계정

- **Amazon Bedrock** 모델 접근 권한 활성화 (us-east-1)
  - Bedrock 콘솔 → Model access → `Claude Sonnet` 모델 활성화
- **IAM 권한** — CDK 배포를 위한 `AdministratorAccess` 또는 동등 권한
- **(선택) SageMaker** — Upstage Document Parse 엔드포인트 (과업2, 3 사용 시)

---

## 빠른 시작 — AWS 배포

### 1. 레포지토리 클론 및 AWS CLI 설정

```bash
git clone <repository-url>
cd pharma-ai-doc-automation-demo

# AWS CLI 프로필 확인
aws sts get-caller-identity
```

### 2. CDK Bootstrap (계정당 최초 1회)

```bash
npm install -g aws-cdk

cd webapp/infra
pip install -r requirements.txt

export CDK_DEFAULT_ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
cdk bootstrap aws://$CDK_DEFAULT_ACCOUNT/us-east-1
```

### 3. SSM Parameter 생성 (최초 1회)

CloudFront ↔ ALB 간 Origin-Verify 시크릿을 저장합니다:

```bash
aws ssm put-parameter \
  --name "/pharma-doc-automation/origin-verify-secret" \
  --value "$(openssl rand -hex 32)" \
  --type "String" \
  --region us-east-1
```

### 4. 프론트엔드 빌드 + CDK 1차 배포

> 첫 배포에서는 Cognito 값을 아직 모르므로 임시 빌드합니다.

```bash
# 프론트엔드 빌드
cd webapp/frontend
cp .env.example .env.production
npm install && npm run build

# CDK 배포 (약 10-15분)
cd ../infra
export CDK_DEFAULT_ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
```

SageMaker 엔드포인트 구성에 따라 아래 3가지 중 택1:

```bash
# (A) 과업1만 사용 — SageMaker 없이 배포
cdk deploy PharmaDocAutomationStack

# (B) 동일 계정에 SageMaker 엔드포인트가 있는 경우
cdk deploy PharmaDocAutomationStack \
  -c sagemaker_endpoint=<your-endpoint-name>

# (C) 다른 계정의 SageMaker 엔드포인트를 사용하는 경우 (cross-account)
cdk deploy PharmaDocAutomationStack \
  -c sagemaker_endpoint=<your-endpoint-name> \
  -c sagemaker_account_id=<marketplace-account-id>
```

CDK가 context 값에 따라 IAM 권한과 환경변수를 자동 구성합니다. 자세한 내용은 [SageMaker 엔드포인트 설정](#sagemaker-엔드포인트-설정-선택) 섹션을 참조하세요.

### 5. 배포 출력값 확인

배포 완료 후 터미널에 출력됩니다:

```
Outputs:
PharmaDocAutomationStack.CloudFrontURL = https://d1234abcdef.cloudfront.net
PharmaDocAutomationStack.UserPoolId = us-east-1_AbCdEfGhI
PharmaDocAutomationStack.UserPoolClientId = 1a2b3c4d5e6f7g8h9i0j
```

### 6. 프론트엔드 Cognito 값 설정 + 2차 배포

```bash
cd webapp/frontend

# CDK 출력값으로 .env.production 업데이트
cat > .env.production << EOF
VITE_COGNITO_POOL_ID=us-east-1_AbCdEfGhI
VITE_COGNITO_CLIENT_ID=1a2b3c4d5e6f7g8h9i0j
EOF

# 프론트엔드 재빌드 + 재배포 (1차 배포와 동일한 -c 옵션 사용)
npm run build
cd ../infra
cdk deploy PharmaDocAutomationStack  # 필요 시 -c sagemaker_endpoint=... 추가
```

### 7. Cognito 사용자 생성

```bash
USER_POOL_ID="<CDK 출력값의 UserPoolId>"

aws cognito-idp admin-create-user \
  --user-pool-id $USER_POOL_ID \
  --username demo@example.com \
  --user-attributes Name=email,Value=demo@example.com \
  --temporary-password "TempPass123!" \
  --region us-east-1

# (선택) 비밀번호를 영구 설정
aws cognito-idp admin-set-user-password \
  --user-pool-id $USER_POOL_ID \
  --username demo@example.com \
  --password "DemoPass123!" \
  --permanent \
  --region us-east-1
```

### 8. 접속 확인

```bash
# 헬스체크
curl -s https://<YOUR_CLOUDFRONT_DOMAIN>/api/health

# 브라우저에서 CloudFront URL 접속 → 로그인 → 과업 실행
```

---

## 로컬 개발 환경

로컬 모드에서는 인증이 비활성화되고 세션 파일이 로컬 파일시스템에 저장됩니다.

### 백엔드

```bash
cd webapp/backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 프로젝트 루트에서 실행
cd /path/to/pharma-ai-doc-automation-demo
python -m uvicorn webapp.backend.main:app --host 0.0.0.0 --port 8000 --reload
```

### 프론트엔드

```bash
cd webapp/frontend
npm install

# 개발 서버 (HMR, /api → localhost:8000 프록시)
npm run dev

# 또는 프로덕션 빌드 후 백엔드가 서빙
npm run build
```

개발 서버: `http://localhost:5173` / 빌드 모드: `http://localhost:8000`

### 테스트

```bash
# 단위 테스트만
python -m pytest webapp/backend/tests/ -v -m "not integration"

# 통합 테스트 포함 (AWS 자격 증명 + SageMaker 엔드포인트 필요)
python -m pytest webapp/backend/tests/ -v
```

---

## 프로젝트 구조

```
pharma-ai-doc-automation-demo/
├── webapp/
│   ├── backend/                  # FastAPI 백엔드 (Python)
│   │   ├── main.py               # 앱 엔트리포인트
│   │   ├── config.py             # 환경변수 기반 설정
│   │   ├── Dockerfile.fargate    # Fargate 컨테이너 이미지
│   │   ├── auth/                 # Cognito JWT 인증
│   │   ├── routers/              # API 라우터 (업로드, 실행, SSE, 다운로드)
│   │   ├── pipelines/            # 과업별 파이프라인
│   │   ├── services/             # 개별 서비스 (Bedrock, Upstage, Word 등)
│   │   └── tests/                # pytest 테스트
│   ├── frontend/                 # React SPA (TypeScript + Vite + Tailwind v4)
│   │   ├── src/
│   │   └── .env.example          # 환경변수 템플릿
│   └── infra/                    # AWS CDK 인프라 코드 (Python)
│       ├── app.py                # CDK 앱 엔트리포인트
│       └── infra/infra_stack.py  # 전체 인프라 스택 정의
├── docs/                         # 프로젝트 문서
│   ├── DEPLOY_GUIDE.md           # 상세 배포 가이드
│   └── aws-architecture.drawio   # 아키텍처 다이어그램
└── early-poc-scenarios/          # 초기 검토 PoC (3개 시나리오)
    ├── scenario-1-qa-chatbot.md          # 시나리오1: 사내 문서 QA 챗봇
    ├── scenario-2-xml-structuring.md     # 시나리오2: 비정형 문서 → XML 구조화
    ├── scenario-2-impl/                  # 시나리오2 구현 (분류/파싱/구조화/검증)
    ├── scenario-3-document-automation.md # 시나리오3: CTD 문서 자동 생성
    └── scenario-3-impl/                  # 시나리오3 구현 (CTD Module 2.5 생성)
```

> **`early-poc-scenarios/`**: 통합 웹앱(`webapp/`) 이전 단계에서 검토한 3개 시나리오의 초기 PoC 코드와 설계 문서입니다. 모든 데이터는 가상의 합성 데이터(`OO제약`)이며, 입력/산출 데이터 디렉토리는 저장소에서 제외됩니다.

---

## SageMaker 엔드포인트 설정 (선택)

과업2(공정흐름도), 과업3(안정성 시험)에서 스캔 PDF를 처리하려면 **Upstage Document Parse** SageMaker 엔드포인트가 필요합니다. 과업1(불순물 프로파일)은 텍스트 기반 PDF를 사용하므로 SageMaker 없이도 동작합니다.

> **중요**: SageMaker 엔드포인트는 CDK 스택에 포함되어 있지 않습니다. AWS Marketplace에서 별도로 구독하고 엔드포인트를 생성한 후, CDK 배포 시 context 파라미터로 연결합니다. 코드 수정은 필요 없습니다.

### CDK Context 파라미터

| 파라미터 | 필수 여부 | 설명 |
|---------|----------|------|
| `sagemaker_endpoint` | 과업2, 3 사용 시 | SageMaker 엔드포인트 이름 |
| `sagemaker_account_id` | cross-account 시 | SageMaker 엔드포인트가 있는 AWS 계정 ID |

### 시나리오별 동작

| 시나리오 | context 파라미터 | CDK 자동 구성 |
|---------|-----------------|--------------|
| SageMaker 미사용 | (없음) | SageMaker 관련 환경변수/IAM 없음 |
| 동일 계정 | `-c sagemaker_endpoint=...` | `UPSTAGE_DOCPARSE_ENDPOINT` 환경변수 + `sagemaker:InvokeEndpoint` IAM |
| Cross-account | `-c sagemaker_endpoint=...` `-c sagemaker_account_id=...` | `UPSTAGE_DOCPARSE_ENDPOINT` + `UPSTAGE_OCR_ROLE_ARN` 환경변수 + `sts:AssumeRole` IAM |

### Step 1: AWS Marketplace 구독

1. AWS 콘솔에서 [AWS Marketplace](https://aws.amazon.com/marketplace) 접속
2. **"Upstage Document Parse"** 검색
3. **Continue to Subscribe** → 약관 동의 → **Subscribe**
4. 구독 완료 후 **Continue to Configuration** 클릭
5. 설정 확인:
   - **Fulfillment option**: SageMaker console
   - **Software version**: 최신 버전 선택
   - **Region**: `us-east-1` (CDK 스택과 동일 리전)
6. **Continue to Launch** → **Launch Method**에서 **SageMaker Console** 선택

### Step 2: SageMaker 엔드포인트 생성

**SageMaker 콘솔 방식:**

1. SageMaker 콘솔 → **Inference** → **Models** → 모델 확인 (Marketplace 구독 시 자동 생성)
2. **Inference** → **Endpoint configurations** → **Create endpoint configuration**
   - Configuration name: `upstage-docparse-config`
   - Production variant에서 Marketplace 모델 선택
   - Instance type: `ml.g5.xlarge` (권장) 또는 `ml.g4dn.xlarge`
3. **Inference** → **Endpoints** → **Create endpoint**
   - Endpoint name: `upstage-docparse` (이 이름을 CDK 파라미터에 사용)
   - Endpoint configuration: 위에서 생성한 configuration 선택
4. 상태가 **InService**가 될 때까지 대기 (약 5-10분)

**AWS CLI 방식:**

```bash
# 1. Marketplace 모델 ARN 확인 (구독 후 자동 생성됨)
MODEL_PACKAGE_ARN=$(aws sagemaker list-model-packages \
  --model-package-group-name "upstage-document-parse-*" \
  --query "ModelPackageSummaryList[0].ModelPackageArn" \
  --output text --region us-east-1)

# 2. 모델 생성
aws sagemaker create-model \
  --model-name upstage-docparse-model \
  --primary-container ModelPackageName=$MODEL_PACKAGE_ARN \
  --execution-role-arn arn:aws:iam::<ACCOUNT_ID>:role/SageMakerExecutionRole \
  --region us-east-1

# 3. 엔드포인트 설정 생성
aws sagemaker create-endpoint-config \
  --endpoint-config-name upstage-docparse-config \
  --production-variants VariantName=AllTraffic,ModelName=upstage-docparse-model,InstanceType=ml.g5.xlarge,InitialInstanceCount=1 \
  --region us-east-1

# 4. 엔드포인트 생성
aws sagemaker create-endpoint \
  --endpoint-name upstage-docparse \
  --endpoint-config-name upstage-docparse-config \
  --region us-east-1

# 5. 상태 확인 (InService가 될 때까지 대기)
aws sagemaker describe-endpoint \
  --endpoint-name upstage-docparse \
  --query "EndpointStatus" \
  --region us-east-1
```

### Step 3: CDK 배포 (동일 계정)

엔드포인트가 CDK 스택과 같은 AWS 계정에 있는 경우:

```bash
cdk deploy PharmaDocAutomationStack \
  -c sagemaker_endpoint=upstage-docparse
```

CDK가 자동으로 Fargate Task Role에 `sagemaker:InvokeEndpoint` 권한을 부여합니다.

### Cross-Account 배포 (다른 계정의 엔드포인트 사용)

SageMaker 엔드포인트가 다른 AWS 계정에 있는 경우 (예: Marketplace 전용 계정):

**1. 대상 계정 (SageMaker 엔드포인트 소재)에서 IAM Role 생성/업데이트:**

Role이 아직 없는 경우 생성합니다:

```bash
# 대상 계정의 credentials로 실행
aws iam create-role \
  --role-name SageMakerCrossAccountInvoke \
  --assume-role-policy-document '{
    "Version": "2012-10-17",
    "Statement": [{
      "Effect": "Allow",
      "Principal": {"AWS": "arn:aws:iam::<배포-계정-ID>:root"},
      "Action": "sts:AssumeRole"
    }]
  }'

aws iam put-role-policy \
  --role-name SageMakerCrossAccountInvoke \
  --policy-name SageMakerInvokePolicy \
  --policy-document '{
    "Version": "2012-10-17",
    "Statement": [{
      "Effect": "Allow",
      "Action": "sagemaker:InvokeEndpoint",
      "Resource": "arn:aws:sagemaker:us-east-1:<대상-계정-ID>:endpoint/<엔드포인트-이름>"
    }]
  }'
```

**기존 Role의 Trust policy에 새 배포 계정을 추가하는 경우:**

배포 계정이 변경되거나 여러 계정에서 접근해야 하는 경우, Trust policy의 Principal에 계정을 추가합니다:

```bash
# 대상 계정의 credentials로 실행
# 현재 Trust policy 확인
aws iam get-role --role-name SageMakerCrossAccountInvoke \
  --query "Role.AssumeRolePolicyDocument"

# Trust policy 업데이트 (여러 계정 허용 시 배열로 지정)
aws iam update-assume-role-policy \
  --role-name SageMakerCrossAccountInvoke \
  --policy-document '{
    "Version": "2012-10-17",
    "Statement": [{
      "Effect": "Allow",
      "Principal": {
        "AWS": [
          "arn:aws:iam::<기존-계정-ID>:root",
          "arn:aws:iam::<신규-배포-계정-ID>:root"
        ]
      },
      "Action": "sts:AssumeRole"
    }]
  }'
```

> 배포 후 Trust policy의 Principal을 Fargate Task Role ARN으로 좁힐 수 있습니다 (보안 강화).

**2. 배포 계정에서 CDK 배포:**

```bash
cdk deploy PharmaDocAutomationStack \
  -c sagemaker_endpoint=<엔드포인트-이름> \
  -c sagemaker_account_id=<대상-계정-ID>
```

CDK가 자동으로 Fargate Task Role에 `sts:AssumeRole` 권한을 부여하고, 백엔드는 런타임에 대상 계정의 Role을 assume하여 SageMaker 엔드포인트를 호출합니다.

### 비용 참고

- SageMaker 엔드포인트는 **실행 중인 동안 시간당 과금**됩니다 (예: `ml.g5.xlarge` ≈ $1.41/hr)
- 테스트 완료 후 엔드포인트를 삭제하면 과금이 중단됩니다:

```bash
aws sagemaker delete-endpoint --endpoint-name upstage-docparse --region us-east-1
```

---

## 환경 변수 참조

### 프론트엔드 (.env.production)

| 변수 | 설명 |
|------|------|
| `VITE_COGNITO_POOL_ID` | Cognito User Pool ID (CDK 출력값) |
| `VITE_COGNITO_CLIENT_ID` | Cognito Client ID (CDK 출력값) |

### 백엔드 (CDK가 Fargate에 자동 주입)

| 변수 | 기본값 | 설명 |
|------|--------|------|
| `DEPLOYMENT_ENV` | `local` | `local` / `fargate` |
| `BEDROCK_REGION` | `us-east-1` | Bedrock 리전 |
| `BEDROCK_MODEL_ID` | `us.anthropic.claude-sonnet-4-6` | Bedrock 모델 ID |
| `UPSTAGE_DOCPARSE_ENDPOINT` | `""` | SageMaker 엔드포인트명 (과업2, 3) |
| `UPSTAGE_OCR_ROLE_ARN` | `""` | Cross-account IAM Role ARN (선택) |
| `COGNITO_USER_POOL_ID` | `""` | Cognito User Pool ID (Fargate 배포 시) |
| `COGNITO_CLIENT_ID` | `""` | Cognito Client ID (Fargate 배포 시) |
| `S3_SESSION_BUCKET` | `""` | 세션 S3 버킷 (Fargate 배포 시) |
| `ALLOWED_ORIGINS` | `""` | CORS 허용 도메인 |

---

## 운영 관리

### 로그 확인

```bash
aws logs tail /ecs/pharma-doc --follow --region us-east-1
```

### 서비스 재시작

```bash
aws ecs update-service \
  --cluster pharma-doc-automation \
  --service <service-name> \
  --force-new-deployment \
  --region us-east-1
```

### CloudFront 캐시 무효화

프론트엔드 업데이트 후 이전 버전이 보이는 경우:

```bash
DISTRIBUTION_ID=$(aws cloudfront list-distributions \
  --query "DistributionList.Items[?Comment=='PharmaDocAutomation'].Id" \
  --output text --region us-east-1)

aws cloudfront create-invalidation \
  --distribution-id $DISTRIBUTION_ID \
  --paths "/*"
```

### 스택 삭제

```bash
cd webapp/infra
cdk destroy PharmaDocAutomationStack
```

> S3 버킷은 `RemovalPolicy.DESTROY`로 설정되어 있어 스택 삭제 시 함께 삭제됩니다.

---

## 문제 해결

| 증상 | 원인 | 해결 |
|------|------|------|
| `CDK_DEFAULT_ACCOUNT not set` | 환경변수 미설정 | `export CDK_DEFAULT_ACCOUNT=$(aws sts get-caller-identity --query Account --output text)` |
| `SSM parameter not found` | Origin-Verify 시크릿 미생성 | 배포 가이드 Step 3 SSM 파라미터 생성 실행 |
| `DockerBuildError` | Docker 미설치 또는 미실행 | `docker info` 로 Docker 상태 확인 |
| `Bedrock model access denied` | 모델 접근 권한 미활성화 | Bedrock 콘솔에서 Claude Sonnet 모델 활성화 |
| 로그인 실패 | Cognito 사용자 미생성 | 배포 가이드 Step 7 사용자 생성 실행 |
| 로그인 화면 루프 | `.env.production`의 Cognito 값 오류 | CDK 출력값 확인 후 수정 → 재빌드 → 재배포 |
| 과업2, 3 OCR 실패 | SageMaker 엔드포인트 미설정 | `-c sagemaker_endpoint=...`와 함께 `cdk deploy` |
| SSE 연결 끊김 | 프록시/방화벽이 SSE 차단 | CloudWatch 로그 확인 |
| 빈 화면 (403) | CloudFront 캐시 | CloudFront 캐시 무효화 실행 |

---

## 기술 스택

| 분류 | 기술 |
|------|------|
| **프론트엔드** | React 18, TypeScript, Vite, Tailwind CSS v4, Mermaid v11 |
| **백엔드** | FastAPI, Python 3.11, python-docx, openpyxl |
| **AI/ML** | AWS Bedrock Claude Sonnet |
| **OCR** | Upstage Document Parse (SageMaker Marketplace) |
| **PDF** | PyMuPDF (fitz), Pillow |
| **인프라** | AWS CDK (Python), ECS Fargate, CloudFront, ALB, S3, Cognito, WAF |
