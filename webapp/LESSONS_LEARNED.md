# Lessons Learned — Structure Extractor Webapp

## 1. Infrastructure (CDK)

### Docker Base Image: ECR Public TLS 문제
- `public.ecr.io/lambda/python:3.11` 이미지를 빌드 환경에서 pull할 때 TLS 오류 발생
- **해결**: `python:3.11-slim` + `awslambdaric` 조합으로 대체
- Lambda Runtime Interface Client를 직접 설치하면 어떤 베이스 이미지든 Lambda 컨테이너로 사용 가능

### CloudFront + API Gateway 라우팅
- CloudFront `/api/*` behavior → API Gateway origin으로 설정
- `CachePolicy.CACHING_DISABLED` + `OriginRequestPolicy.ALL_VIEWER_EXCEPT_HOST_HEADER` 필수
- Host 헤더를 그대로 전달하면 API Gateway가 거부하므로 반드시 제외

### CDK Asset 경로
- `s3deploy.Source.asset()` 경로는 **CDK app 실행 위치**(infra/)가 아니라 **스택 파일 위치** 기준
- `../frontend/dist`가 올바른 상대 경로 (infra/infra/ → frontend/dist)

## 2. Backend (FastAPI + Lambda)

### Dual-mode 아키텍처 (Local / Lambda)
- `DEPLOYMENT_ENV=lambda` 환경변수로 S3 세션 모드 전환
- 동일 코드베이스로 로컬(uvicorn + filesystem)과 Lambda(Mangum + S3) 모두 실행
- 조건 분기를 라우터 레벨에서 처리 (`USE_S3_SESSIONS` flag)

### Presigned URL로 Lambda 6MB 제한 우회
- Lambda payload 제한(6MB) 때문에 대용량 PDF 직접 업로드 불가
- **해결**: S3 presigned PUT URL → 클라이언트가 S3에 직접 업로드 → confirm 엔드포인트 호출
- ZIP 다운로드도 presigned GET URL로 처리

### Mangum ASGI 어댑터
- `Mangum(app, lifespan="off")` — Lambda에서는 lifespan 이벤트 비활성화 필수
- Dockerfile에서 패키지 구조 유지: `COPY . /app/webapp/backend/` + `webapp/__init__.py` 생성

## 3. Frontend (React + Vite)

### Vite Dev Server vs 프록시 환경
- Cloud IDE(VSCODE_PROXY_URI)에서 Vite HMR이 정상 작동하지 않음
- `@vite/client`, `@react-refresh` 등이 프록시 경로에서 404
- **해결**: 개발 중에는 `vite build` 후 FastAPI가 `dist/` 직접 서빙

### base URL 설정
- 프로덕션(CloudFront): `base: '/'`
- 프록시 환경 개발: `base: '/proxy/8000/'` 필요했으나 빌드 서빙으로 전환

### 이미지 캐시 무효화
- 구조식 편집 후 썸네일/원본 이미지가 갱신되지 않는 문제
- **해결**: `?t=${cacheKey}` 쿼리 파라미터로 캐시 버스팅 (상태 변경 시 cacheKey 갱신)

### API Key와 `<img src>` 비호환
- `<img src>` 태그는 커스텀 헤더(X-API-Key) 전송 불가
- **해결**: GET 이미지 엔드포인트에서 API Key 인증 제거

## 4. PDF 처리 (Task 1 파이프라인)

### PyMuPDF find_tables()로 구조식 영역 자동 감지
- Bedrock Vision 대신 테이블 구조 기반 좌표 추출이 더 정확
- 동적 컬럼 감지: 헤더에서 "구조식" 컬럼의 x 범위를 자동으로 찾음
- 300 DPI 렌더링 후 bbox 크롭 → 깔끔한 구조식 이미지

### Bedrock JSON 파싱 안정화
- 단일 대형 프롬프트(8000 토큰) → 응답 truncation으로 JSON 파싱 실패
- **해결**: 유기/용매/무기/유전독성 4개 섹션으로 분할 호출 (각 4000 토큰)
- 모든 섹션이 첫 시도에 파싱 성공

## 5. 보안

### WAF 구성
- Rate limiting: IP당 5분간 1000 요청
- AWS Managed Rules: CommonRuleSet + KnownBadInputsRuleSet
- CloudFront scope(us-east-1)에서만 WAF WebACL 생성 가능

### Cognito
- User Pool 프로비저닝 완료, JWT authorizer는 아직 API Gateway 라우트에 미연결
- 프로덕션 전에 반드시 활성화 필요

## 6. 배포 체크리스트

- [x] Frontend S3 + CloudFront (OAC)
- [x] WAF WebACL
- [x] Cognito User Pool
- [x] Lambda Docker (2GB, 5분 타임아웃)
- [x] API Gateway HTTP API
- [x] Session S3 Bucket (1일 라이프사이클)
- [x] CloudFront /api/* → API Gateway 라우팅
- [ ] Cognito JWT authorizer 활성화
- [ ] 커스텀 도메인 설정
- [ ] CloudWatch 알람/모니터링
