# Upstage OCR Cross-Account 구현 정리 및 Lessons Learned

> 작성일: 2026-04-15
> 프로젝트: pharma-ai-doc-automation-demo (제약 문서 자동화 웹앱)
> 관련 세션: (redacted)

---

## 1. 배경

### 문제
- Phase 2 (공정밸리데이션 47p), Phase 3 (안정성결과보고서 15p)는 **완전 이미지 기반 스캔 PDF** (텍스트 레이어 0자)
- Amazon Textract는 한글 인식률 ~20%로 한국어 제약 문서에 부적합
- Upstage Document OCR이 한글 인식률 99%+로 선정됨

### 제약 조건
- Upstage OCR은 **SageMaker Marketplace** 제품 → SageMaker 엔드포인트로만 배포 가능
- SageMaker 엔드포인트는 **Account B (<MARKETPLACE_ACCOUNT_ID>)** 에 존재
- 웹앱(ECS Fargate)은 **Account A (<DEMO_ACCOUNT_ID>)** 에서 운영
- 따라서 **Cross-Account STS AssumeRole** 구현 필요

---

## 2. 아키텍처

```
Account A (<DEMO_ACCOUNT_ID>)                    Account B (<MARKETPLACE_ACCOUNT_ID>)
ECS Fargate (웹앱)                          SageMaker Endpoint
─────────────────────                       ─────────────────────

ECS Task Role                               IAM Role:
  ├─ sts:AssumeRole (→ Account B Role)        SageMakerCrossAccountInvoke
  │                                             ├─ Trust: Account A Task Role
  ↓                                             ├─ sagemaker:InvokeEndpoint
STS AssumeRole ─────────────────────────────→ 임시 자격증명 발급
  │
  ↓
sagemaker-runtime client (임시 자격증명)
  │
  └──── invoke_endpoint ────────────────────→ <UPSTAGE_OCR_ENDPOINT>
                                                ├─ ml.g5.xlarge (GPU)
                                                └─ Upstage Document OCR 모델
```

---

## 3. 구현 상세

### 3.1 Account A (ECS 측) — CDK 인프라

**파일: `webapp/infra/infra/infra_stack.py`**

ECS Task 환경변수에 Role ARN 주입 (line 136):
```python
environment={
    "UPSTAGE_OCR_ROLE_ARN": "arn:aws:iam::<MARKETPLACE_ACCOUNT_ID>:role/SageMakerCrossAccountInvoke",
}
```

ECS Task Role에 AssumeRole 권한 부여 (line 209-214):
```python
# Cross-account SageMaker OCR endpoint access
fargate_service.task_definition.task_role.add_to_principal_policy(
    iam.PolicyStatement(
        actions=["sts:AssumeRole"],
        resources=["arn:aws:iam::<MARKETPLACE_ACCOUNT_ID>:role/SageMakerCrossAccountInvoke"],
    )
)
```

### 3.2 Account B (SageMaker 측) — IAM Role

**Role Name:** `SageMakerCrossAccountInvoke`

Trust Policy (Account A의 ECS Task Role이 assume 가능):
```json
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Principal": {
      "AWS": "arn:aws:iam::<DEMO_ACCOUNT_ID>:root"
    },
    "Action": "sts:AssumeRole"
  }]
}
```

Permissions Policy:
```json
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Action": "sagemaker:InvokeEndpoint",
    "Resource": "arn:aws:sagemaker:us-east-1:<MARKETPLACE_ACCOUNT_ID>:endpoint/<UPSTAGE_OCR_ENDPOINT>"
  }]
}
```

### 3.3 애플리케이션 코드

**파일: `webapp/backend/config.py` (line 47-52)**
```python
# Upstage Document OCR (SageMaker Marketplace)
UPSTAGE_OCR_REGION = os.getenv("UPSTAGE_OCR_REGION", BEDROCK_REGION)
UPSTAGE_OCR_ENDPOINT = os.getenv("UPSTAGE_OCR_ENDPOINT", "<UPSTAGE_OCR_ENDPOINT>")
UPSTAGE_OCR_MODEL = os.getenv("UPSTAGE_OCR_MODEL", "ocr")
UPSTAGE_OCR_DPI = int(os.getenv("UPSTAGE_OCR_DPI", "300"))
UPSTAGE_OCR_ROLE_ARN = os.getenv("UPSTAGE_OCR_ROLE_ARN", "")  # cross-account role ARN
```

**파일: `webapp/backend/services/upstage_ocr.py` (line 49-77)** — Lazy singleton with auto-refresh:
```python
_runtime_client = None
_runtime_client_expiry = 0.0

def _get_runtime():
    global _runtime_client, _runtime_client_expiry
    now = time.time()
    if _runtime_client is None or (UPSTAGE_OCR_ROLE_ARN and now >= _runtime_client_expiry):
        if UPSTAGE_OCR_ROLE_ARN:
            # Cross-account: assume role in the SageMaker endpoint account
            sts = boto3.client("sts", region_name=UPSTAGE_OCR_REGION)
            creds = sts.assume_role(
                RoleArn=UPSTAGE_OCR_ROLE_ARN,
                RoleSessionName="upstage-ocr-cross-account",
                DurationSeconds=3600,
            )["Credentials"]
            _runtime_client = boto3.client(
                "sagemaker-runtime",
                region_name=UPSTAGE_OCR_REGION,
                aws_access_key_id=creds["AccessKeyId"],
                aws_secret_access_key=creds["SecretAccessKey"],
                aws_session_token=creds["SessionToken"],
            )
            # Refresh 5 minutes before expiry
            _runtime_client_expiry = now + 3300
        else:
            _runtime_client = boto3.client("sagemaker-runtime", region_name=UPSTAGE_OCR_REGION)
    return _runtime_client
```

### 3.4 엔드포인트 호출 방식

Upstage OCR은 `multipart/form-data`로 PNG 이미지를 전송:
```python
def _build_multipart_body(image_bytes: bytes, model: str) -> tuple[bytes, str]:
    boundary = "----UpstageOCRBoundary"
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="model"\r\n\r\n'
        f"{model}\r\n"
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="document"; filename="page.png"\r\n'
        f"Content-Type: image/png\r\n\r\n"
    ).encode("utf-8") + image_bytes + f"\r\n--{boundary}--\r\n".encode("utf-8")
    return body, f"multipart/form-data; boundary={boundary}"
```

파이프라인 흐름: PDF → PyMuPDF로 300DPI PNG 변환 → 페이지별 엔드포인트 호출 → OCR 결과 수집

---

## 4. OCR 성능 비교 결과

| 평가 항목 | Upstage OCR | Amazon Textract |
|-----------|-------------|-----------------|
| 한글 인식률 | **99%+** | ~20% (대부분 깨짐) |
| 영문/숫자 인식률 | **99%+** | 70-80% |
| 소수점 수치 정확도 | **100%** | 부분 인식 |
| 평균 신뢰도 | **98.7-99.7%** | 54-72% |
| 처리 시간 | **~2.8초/페이지** | ~5.5초/페이지 |
| 테이블 구조 | 없음 (텍스트만) | 행/열 구조 감지 |
| 비용 (62p 기준) | ~$0.08 | ~$1.02 |

최종 선정: **Upstage OCR + Claude 구조화 (2단계 파이프라인)**

---

## 5. Lessons Learned

### 5.1 Cross-Account 설계

| 항목 | 교훈 |
|------|------|
| **양측 IAM 설정 필수** | Account A에 `sts:AssumeRole` 권한 + Account B에 Trust Policy, 한쪽만 하면 AccessDenied |
| **최소 권한 원칙** | Account B Role은 `sagemaker:InvokeEndpoint`만 허용, 특정 엔드포인트 ARN으로 제한 |
| **환경변수로 분리** | `UPSTAGE_OCR_ROLE_ARN`이 비어있으면 동일 계정 모드로 동작 → 로컬 개발/테스트 시 Account B에서 직접 실행 가능 |

### 5.2 STS 임시 자격증명 관리

| 항목 | 교훈 |
|------|------|
| **토큰 자동 갱신 필수** | STS 토큰은 최대 1시간, Fargate 컨테이너는 장시간 실행 → 만료 전 갱신 로직 필수 |
| **5분 여유(3300초)** | 만료 직전 갱신하면 race condition 발생 가능 → 55분 후 갱신 (5분 여유) |
| **Lazy singleton 패턴** | 매 요청마다 AssumeRole하면 STS rate limit 위험 → global 변수로 캐싱, 만료 시에만 재생성 |

### 5.3 SageMaker Marketplace 제품 특성

| 항목 | 교훈 |
|------|------|
| **multipart/form-data 필수** | Upstage OCR은 일반 JSON Body가 아닌 multipart로 이미지 전송, 직접 boundary 구성 필요 |
| **페이지 단위 호출** | PDF 전체를 보내는 것이 아니라 PyMuPDF로 페이지별 PNG 변환 후 개별 호출 |
| **GPU 인스턴스 비용** | ml.g5.xlarge 시간당 ~$1.50 — 사용 후 반드시 엔드포인트 스케일 다운 또는 삭제 |
| **구독 계정 제한** | Marketplace 구독은 특정 계정에서만 가능 → cross-account로 다른 계정 앱에서 접근 |

### 5.4 파이프라인 통합

| 항목 | 교훈 |
|------|------|
| **OCR → Claude 2단계** | Upstage는 테이블 구조 미지원, Claude 후처리로 JSON 구조화 → 오히려 유연성 확보 |
| **300 DPI 최적** | 72 DPI는 소수점/특수문자 인식률 저하, 300 DPI에서 최적 성능 대비 속도 |
| **47페이지 전체 ~3분** | 페이지당 2.8초 × 47p = ~131초, SSE로 진행률 실시간 스트리밍 필요 |

### 5.5 보안 검토 사항

| 항목 | 상태 |
|------|------|
| Trust Policy에 Account A 전체(`root`) 허용 | PoC 수준 OK, 프로덕션에서는 특정 Role ARN으로 제한 권장 |
| SageMaker 엔드포인트 네트워크 | 현재 public — VPC 엔드포인트 + PrivateLink 적용 권장 |
| Role ARN 하드코딩 | CDK 환경변수에 직접 기입 — Secrets Manager 또는 SSM Parameter Store 권장 |
| 전송 데이터 | PDF 이미지가 인터넷 경유 → VPC 내부 통신으로 전환 시 보안 강화 |

---

## 6. 관련 파일 목록

| 파일 | 역할 |
|------|------|
| `webapp/backend/config.py` | UPSTAGE_OCR_* 환경변수 정의 |
| `webapp/backend/services/upstage_ocr.py` | OCR 서비스 (cross-account AssumeRole + SageMaker 호출) |
| `webapp/backend/pipelines/process_flow.py` | Phase 2 파이프라인 (Step 1에서 OCR 사용) |
| `webapp/infra/infra/infra_stack.py` | CDK 인프라 (IAM, 환경변수, ECS Task Role) |
| `ocr-test/OCR_TEST_REPORT.md` | Upstage vs Textract 비교 테스트 보고서 |
| `ocr-test/ocr_test_runner.py` | OCR 테스트 스크립트 |
| `phase2-ocr-test-plan.md` | OCR 테스트 계획서 |
