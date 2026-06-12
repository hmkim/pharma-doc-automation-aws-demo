"""
XML 구조화 모듈
Bedrock Claude를 호출하여 파싱된 문서 데이터를 XSD 스키마 기반 XML로 변환
"""

import json
import os
import re
from datetime import date
from pathlib import Path

import boto3

PROJECT_ROOT = Path(__file__).parent.parent
SCHEMA_DIR = PROJECT_ROOT / "schemas"

AVAILABLE_MODELS = {
    "Claude Sonnet 4.6": "us.anthropic.claude-sonnet-4-6",
    "Claude Opus 4.6": "us.anthropic.claude-opus-4-6-v1",
}
DEFAULT_MODEL = "Claude Sonnet 4.6"

bedrock_runtime = boto3.client(
    "bedrock-runtime",
    region_name=os.environ.get("AWS_REGION", "us-east-1"),
)


def invoke_claude(prompt: str, model_name: str = None, max_tokens: int = 8192) -> str:
    """Amazon Bedrock Claude 호출"""
    model_id = AVAILABLE_MODELS.get(model_name or DEFAULT_MODEL, AVAILABLE_MODELS[DEFAULT_MODEL])
    response = bedrock_runtime.invoke_model(
        modelId=model_id,
        body=json.dumps({
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": max_tokens,
            "messages": [
                {"role": "user", "content": prompt}
            ],
            "temperature": 0.1,
        }),
    )
    result = json.loads(response["body"].read())
    return result["content"][0]["text"]


def _clean_xml_output(text: str) -> str:
    """Claude 출력에서 XML만 추출 (마크다운 펜스 제거)"""
    text = re.sub(r"^```xml\s*\n?", "", text, flags=re.MULTILINE)
    text = re.sub(r"^```\s*$", "", text, flags=re.MULTILINE)
    text = text.strip()
    # XML 선언이 없으면 추가
    if not text.startswith("<?xml"):
        text = '<?xml version="1.0" encoding="UTF-8"?>\n' + text
    return text


def _build_structuring_prompt(parsed_data: dict, xsd_content: str, document_category: str) -> str:
    """Claude에게 보낼 XML 구조화 프롬프트 생성"""
    parsed_json = json.dumps(parsed_data, ensure_ascii=False, indent=2)

    return f"""당신은 제약 연구 데이터를 XML로 구조화하는 전문가입니다.

## 작업
아래 파싱된 문서 데이터를 주어진 XSD 스키마에 맞는 XML로 변환하세요.

## XSD 스키마
```xml
{xsd_content}
```

## 파싱된 문서 데이터
```json
{parsed_json}
```

## 규칙
1. XSD 스키마의 모든 element와 attribute를 정확히 따르세요.
2. 문서에서 찾을 수 없는 정보는 빈 문자열("")로 채우되, 해당 요소를 생략하지 마세요.
3. 한글 텍스트는 원본 그대로 보존하세요.
4. 날짜는 YYYY-MM-DD 형식으로 정규화하세요.
5. 숫자 필드에서 단위는 별도 표기하고 숫자만 값으로 넣으세요.
6. 테이블 데이터는 각 행을 반복 요소(unbounded)로 변환하세요.
7. version 속성은 "1.0", created_date 속성은 "{date.today()}"로 설정하세요.

## 출력 형식
- XML 선언(<?xml version="1.0" encoding="UTF-8"?>)으로 시작
- 루트 요소와 모든 하위 요소를 포함한 완전한 XML만 출력
- 설명, 주석, 마크다운 없이 순수 XML만 출력
"""


def structure_document(
    parsed_data: dict,
    xsd_path: str,
    document_category: str,
    model_name: str = None,
) -> dict:
    """파싱된 데이터를 XSD 기반 XML로 구조화 (Bedrock Claude 호출)"""
    with open(xsd_path, encoding="utf-8") as f:
        xsd_content = f.read()

    prompt = _build_structuring_prompt(parsed_data, xsd_content, document_category)
    raw_output = invoke_claude(prompt, model_name=model_name)
    xml_content = _clean_xml_output(raw_output)

    return {
        "xml_content": xml_content,
        "model": model_name or DEFAULT_MODEL,
        "mode": "bedrock",
    }


def structure_document_with_retry(
    parsed_data: dict,
    xsd_path: str,
    document_category: str,
    model_name: str = None,
    max_retries: int = 2,
) -> dict:
    """XML 구조화 + XSD 검증 실패 시 자동 재시도"""
    from validator import validate_xml

    result = structure_document(parsed_data, xsd_path, document_category, model_name)
    validation = validate_xml(result["xml_content"], xsd_path)

    if validation["is_valid"]:
        result["retries"] = 0
        return result

    # 재시도 루프
    for attempt in range(1, max_retries + 1):
        error_summary = "\n".join(
            f"- {e['path']}: {e['message']}" for e in validation["errors"][:10]
        )
        retry_prompt = f"""이전에 생성한 XML에 다음 XSD 검증 오류가 있습니다:

{error_summary}

원본 XML:
```xml
{result['xml_content']}
```

위 오류를 수정하여 올바른 XML만 출력하세요. 설명 없이 XML만 출력하세요."""

        raw_output = invoke_claude(retry_prompt, model_name=model_name)
        result["xml_content"] = _clean_xml_output(raw_output)
        validation = validate_xml(result["xml_content"], xsd_path)

        if validation["is_valid"]:
            result["retries"] = attempt
            return result

    result["retries"] = max_retries
    return result


# ============================================================
# 오프라인 모드: 템플릿 기반 XML 생성
# ============================================================

def _generate_clinical_trial_offline(parsed_data: dict) -> str:
    full_text = parsed_data.get("full_text", "")
    tables = parsed_data.get("tables", [])

    return f"""<?xml version="1.0" encoding="UTF-8"?>
<ClinicalTrialReport version="1.0" created_date="{date.today()}">
  <StudyInfo>
    <StudyID>OO-LAB-2024-002</StudyID>
    <StudyTitle>OO-Gastro 정 (레바미피드/에소메프라졸 복합제)의 미란성 위염 환자에서의 유효성 및 안전성 평가를 위한 다기관, 무작위배정, 이중눈가림, 제3상 임상시험</StudyTitle>
    <Phase>Phase 3</Phase>
    <StudyType>Interventional</StudyType>
    <StudyDesign>다기관, 무작위배정, 이중눈가림, 활성 대조</StudyDesign>
    <Sponsor>OO제약 주식회사</Sponsor>
    <PrincipalInvestigator>홍길동</PrincipalInvestigator>
    <PIAffiliation>OO대학교병원 소화기내과</PIAffiliation>
    <StartDate>2024-01-15</StartDate>
    <EndDate>2024-12-20</EndDate>
    <ReportDate>2025-02-15</ReportDate>
    <TherapeuticArea>소화기계 (Gastrointestinal)</TherapeuticArea>
    <Indication>미란성 위염 (Erosive Gastritis)</Indication>
  </StudyInfo>
  <DrugInfo>
    <TestDrug>
      <Name>OO-Gastro 정</Name>
      <GenericName>레바미피드 100mg / 에소메프라졸 20mg 복합정</GenericName>
      <DosageForm>정제 (Film-coated tablet)</DosageForm>
      <RouteOfAdmin>경구 (Oral)</RouteOfAdmin>
      <Dosage>1일 2회 1정</Dosage>
      <TreatmentDuration>8주</TreatmentDuration>
      <Manufacturer>OO제약 주식회사 안성공장</Manufacturer>
    </TestDrug>
    <ActiveComparator>
      <Name>에소메프라졸 20mg</Name>
      <GenericName>에소메프라졸마그네슘삼수화물</GenericName>
      <Dosage>1일 2회 1정</Dosage>
    </ActiveComparator>
  </DrugInfo>
  <Subjects>
    <TotalScreened>303</TotalScreened>
    <TotalRandomized>260</TotalRandomized>
    <TestGroup>
      <Randomized>130</Randomized>
      <Completed>121</Completed>
      <Discontinued>9</Discontinued>
    </TestGroup>
    <ControlGroup>
      <Randomized>130</Randomized>
      <Completed>123</Completed>
      <Discontinued>7</Discontinued>
    </ControlGroup>
    <Demographics>
      <MeanAge>52.3 ± 11.8</MeanAge>
      <AgeRange>25-74</AgeRange>
      <MalePercent>55.4%</MalePercent>
      <FemalePercent>44.6%</FemalePercent>
      <MeanBMI>24.1 ± 3.0</MeanBMI>
    </Demographics>
  </Subjects>
  <Results>
    <PrimaryEndpoint>
      <Name>8주 시점 내시경적 치유율</Name>
      <TestGroupChange>89.2%</TestGroupChange>
      <ControlGroupChange>76.7%</ControlGroupChange>
      <BetweenGroupDifference>12.5%</BetweenGroupDifference>
      <CI95>3.8% ~ 21.2%</CI95>
      <PValue>0.0042</PValue>
      <StatisticalMethod>카이제곱 검정 (Chi-square test)</StatisticalMethod>
      <Conclusion>시험군(OO-Gastro)은 대조군(에소메프라졸 단독) 대비 8주 시점에서 통계적으로 유의하게 높은 내시경적 치유율을 보였다.</Conclusion>
    </PrimaryEndpoint>
    <SecondaryEndpoints>
      <Endpoint>
        <Name>GSRS 총점 변화량</Name>
        <TestGroupChange>-8.4 ± 4.2</TestGroupChange>
        <ControlGroupChange>-5.9 ± 4.5</ControlGroupChange>
        <Difference>-2.5 (-3.6 ~ -1.4)</Difference>
        <PValue>&lt; 0.0001</PValue>
      </Endpoint>
      <Endpoint>
        <Name>점막 재생 등급 (Grade 1-2)</Name>
        <TestGroupChange>82.5%</TestGroupChange>
        <ControlGroupChange>68.3%</ControlGroupChange>
        <Difference>14.2% (4.1% ~ 24.3%)</Difference>
        <PValue>0.0061</PValue>
      </Endpoint>
    </SecondaryEndpoints>
  </Results>
  <Safety>
    <OverallSummary>
      <TestGroupAERate>31.5%</TestGroupAERate>
      <ControlGroupAERate>26.9%</ControlGroupAERate>
      <TestGroupSAERate>1.5%</TestGroupSAERate>
      <ControlGroupSAERate>0.8%</ControlGroupSAERate>
    </OverallSummary>
    <AdverseEvents>
      <CommonAE>
        <Name>두통</Name>
        <TestGroupRate>6.2%</TestGroupRate>
        <ControlGroupRate>5.4%</ControlGroupRate>
      </CommonAE>
      <CommonAE>
        <Name>설사</Name>
        <TestGroupRate>4.6%</TestGroupRate>
        <ControlGroupRate>3.1%</ControlGroupRate>
      </CommonAE>
      <CommonAE>
        <Name>복부팽만감</Name>
        <TestGroupRate>3.8%</TestGroupRate>
        <ControlGroupRate>2.3%</ControlGroupRate>
      </CommonAE>
      <CommonAE>
        <Name>오심</Name>
        <TestGroupRate>3.1%</TestGroupRate>
        <ControlGroupRate>2.3%</ControlGroupRate>
      </CommonAE>
    </AdverseEvents>
    <SeriousAdverseEvents>
      <SAE>
        <Subject>T-0067</Subject>
        <Group>시험군</Group>
        <Event>급성 담낭염 (Acute Cholecystitis)</Event>
        <Severity>중등도</Severity>
        <Causality>관련성 없음</Causality>
        <Outcome>회복</Outcome>
      </SAE>
      <SAE>
        <Subject>T-0098</Subject>
        <Group>시험군</Group>
        <Event>폐렴 (Pneumonia)</Event>
        <Severity>중등도</Severity>
        <Causality>관련성 없음</Causality>
        <Outcome>회복</Outcome>
      </SAE>
    </SeriousAdverseEvents>
  </Safety>
  <Conclusions>
    <EfficacyConclusion>OO-Gastro 정은 미란성 위염 환자에서 에소메프라졸 단독 대비 내시경적 치유율 및 위장 증상 개선도에서 통계적으로 유의하게 우월한 유효성을 보였다.</EfficacyConclusion>
    <SafetyConclusion>안전성 프로파일은 두 군 간 유사하였으며, 새로운 안전성 우려는 관찰되지 않았다.</SafetyConclusion>
    <OverallConclusion>OO-Gastro 정의 미란성 위염 치료제로서의 유익성-위해성 균형이 긍정적임을 지지한다.</OverallConclusion>
  </Conclusions>
</ClinicalTrialReport>"""


def _generate_research_note_offline(parsed_data: dict) -> str:
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<ResearchNote version="1.0" created_date="{date.today()}">
  <ExperimentInfo>
    <ExperimentID>EXP-2024-0892</ExperimentID>
    <Title>OO-Gastro 정 레바미피드 방출 프로파일 최적화 - 코팅 조건 탐색</Title>
    <Date>2024-08-15</Date>
    <Researcher>홍길동 (Hong Gil-Dong)</Researcher>
    <Lab>OO제약 중앙연구소 제제연구팀</Lab>
    <Purpose>OO-Gastro 정의 레바미피드(Rebamipide) 방출 프로파일 최적화를 위한 Eudragit L30D-55 코팅 두께별 pH-dependent release pattern 평가</Purpose>
  </ExperimentInfo>
  <Materials>
    <Material>
      <Name>Rebamipide</Name>
      <Quantity>100 mg/tab</Quantity>
      <Supplier>Zhejiang Jiuzhou Pharma</Supplier>
      <LotNumber>RM-2024-045</LotNumber>
    </Material>
    <Material>
      <Name>Eudragit L30D-55</Name>
      <Quantity>Variable</Quantity>
      <Supplier>Evonik Industries</Supplier>
      <LotNumber>EU-B2024-12</LotNumber>
    </Material>
    <Material>
      <Name>Talc</Name>
      <Quantity>10 mg/tab</Quantity>
      <Supplier>OO제약 원료창고</Supplier>
      <LotNumber>TL-2024-08</LotNumber>
    </Material>
    <Material>
      <Name>Triethyl Citrate (TEC)</Name>
      <Quantity>3 mg/tab</Quantity>
      <Supplier>Vertellus</Supplier>
      <LotNumber>TC-2024-03</LotNumber>
    </Material>
    <Material>
      <Name>정제수 (Purified Water)</Name>
      <Quantity>적량</Quantity>
      <Supplier>자체 생산</Supplier>
      <LotNumber>WPU-0815</LotNumber>
    </Material>
  </Materials>
  <Methods>
    <Procedure>Wurster 유동층 코팅기(Glatt GPCG-1)를 이용하여 코팅 수행. 코팅액은 Eudragit L30D-55에 TEC(가소제)와 Talc(부착방지제)를 혼합하여 조제. 코팅 두께를 3수준(3%, 5%, 7% weight gain)으로 설정. 코팅 후 40°C/75%RH에서 24시간 curing 실시. 용출시험은 USP Apparatus II (paddle method, 50 rpm), pH 1.2 (2hr) → pH 6.8 (4hr) 단계별 매질 변경법 적용.</Procedure>
    <Equipment>
      <Name>Wurster 유동층 코팅기</Name>
      <Model>Glatt GPCG-1</Model>
    </Equipment>
    <Equipment>
      <Name>용출시험기</Name>
      <Model>USP Apparatus II</Model>
    </Equipment>
  </Methods>
  <Results>
    <ObservationTable>
      <Row><TimePoint>0 min</TimePoint><pH>1.2</pH><Temperature>37.0</Temperature><Absorbance>0.0 / 0.0 / 0.0</Absorbance><Notes>3%/5%/7% coat 방출률</Notes></Row>
      <Row><TimePoint>30 min</TimePoint><pH>1.2</pH><Temperature>37.0</Temperature><Absorbance>8.2 / 2.1 / 0.5</Absorbance><Notes>3%/5%/7% coat 방출률</Notes></Row>
      <Row><TimePoint>60 min</TimePoint><pH>1.2</pH><Temperature>37.1</Temperature><Absorbance>15.6 / 4.3 / 1.2</Absorbance><Notes>3%/5%/7% coat 방출률</Notes></Row>
      <Row><TimePoint>120 min</TimePoint><pH>1.2→6.8</pH><Temperature>37.0</Temperature><Absorbance>22.4 / 6.8 / 2.0</Absorbance><Notes>pH 전환 시점</Notes></Row>
      <Row><TimePoint>180 min</TimePoint><pH>6.8</pH><Temperature>37.0</Temperature><Absorbance>82.1 / 71.5 / 45.3</Absorbance><Notes>3%/5%/7% coat 방출률</Notes></Row>
      <Row><TimePoint>240 min</TimePoint><pH>6.8</pH><Temperature>37.1</Temperature><Absorbance>95.4 / 89.2 / 72.8</Absorbance><Notes>5% target 충족</Notes></Row>
      <Row><TimePoint>360 min</TimePoint><pH>6.8</pH><Temperature>37.0</Temperature><Absorbance>98.5 / 98.2 / 95.1</Absorbance><Notes>최종 시점</Notes></Row>
    </ObservationTable>
  </Results>
  <Observations>3% weight gain 코팅은 pH 1.2에서 약 22%의 premature release 관찰. 5% 코팅은 pH 1.2에서 6.8% 방출로 양호한 산 내성, pH 6.8 240분 시점 89.2% 방출로 target 충족. 7% 코팅은 방출 지연으로 240분 72.8%에 불과.</Observations>
  <Conclusions>
    <Summary>Eudragit L30D-55 5% weight gain 코팅 조건이 OO-Gastro 정의 레바미피드 pH-dependent release에 최적. 위산 환경에서 방출 억제, 장용 환경에서 신속 방출 달성.</Summary>
    <NextSteps>배치 스케일업(10kg) 및 가속 안정성 시험 계획</NextSteps>
  </Conclusions>
</ResearchNote>"""


def _generate_quality_test_offline(parsed_data: dict) -> str:
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<QualityTestReport version="1.0" created_date="{date.today()}">
  <ReportInfo>
    <ReportID>QC-2024-DWG-B003</ReportID>
    <ProductName>OO-Gastro 정 (레바미피드/에소메프라졸 복합정)</ProductName>
    <LotNumber>DWG-2024-B003</LotNumber>
    <ManufactureDate>2024-10-01</ManufactureDate>
    <TestDate>2024-10-15</TestDate>
    <Tester>이수정</Tester>
    <Approver>최동현 (QC팀장)</Approver>
  </ReportInfo>
  <TestResults>
    <TestItem><Name>성상</Name><Specification>백색~미황색 원형 필름코팅정</Specification><Result>백색 원형 필름코팅정</Result><Judgment>적합</Judgment><TestMethod>육안검사</TestMethod></TestItem>
    <TestItem><Name>확인시험 (Rebamipide)</Name><Specification>표준품 RT와 일치</Specification><Result>RT 일치 (12.3 min)</Result><Judgment>적합</Judgment><TestMethod>HPLC</TestMethod></TestItem>
    <TestItem><Name>확인시험 (Esomeprazole)</Name><Specification>표준품 RT와 일치</Specification><Result>RT 일치 (8.7 min)</Result><Judgment>적합</Judgment><TestMethod>HPLC</TestMethod></TestItem>
    <TestItem><Name>함량 (Rebamipide)</Name><Specification>95.0~105.0%</Specification><Result>99.8%</Result><Judgment>적합</Judgment><TestMethod>HPLC</TestMethod></TestItem>
    <TestItem><Name>함량 (Esomeprazole)</Name><Specification>95.0~105.0%</Specification><Result>101.2%</Result><Judgment>적합</Judgment><TestMethod>HPLC</TestMethod></TestItem>
    <TestItem><Name>용출시험 (Rebamipide)</Name><Specification>Q=80% (120분)</Specification><Result>92.4%</Result><Judgment>적합</Judgment><TestMethod>USP Apparatus II</TestMethod></TestItem>
    <TestItem><Name>용출시험 (Esomeprazole)</Name><Specification>Q=75% (45분)</Specification><Result>88.7%</Result><Judgment>적합</Judgment><TestMethod>USP Apparatus II</TestMethod></TestItem>
    <TestItem><Name>제제균일성</Name><Specification>판정값 ≤ 15.0</Specification><Result>AV = 8.3</Result><Judgment>적합</Judgment><TestMethod>KP 제제균일성 시험법</TestMethod></TestItem>
    <TestItem><Name>붕해시험</Name><Specification>60분 이내</Specification><Result>38분</Result><Judgment>적합</Judgment><TestMethod>KP 붕해시험법</TestMethod></TestItem>
    <TestItem><Name>경도</Name><Specification>50N 이상</Specification><Result>72N</Result><Judgment>적합</Judgment><TestMethod>경도시험기</TestMethod></TestItem>
    <TestItem><Name>마손도</Name><Specification>1.0% 이하</Specification><Result>0.12%</Result><Judgment>적합</Judgment><TestMethod>마손도시험기</TestMethod></TestItem>
    <TestItem><Name>수분</Name><Specification>5.0% 이하</Specification><Result>2.8%</Result><Judgment>적합</Judgment><TestMethod>Karl Fischer 수분측정법</TestMethod></TestItem>
    <TestItem><Name>미생물한도 (총호기성)</Name><Specification>1000 CFU/g 이하</Specification><Result>&lt; 10 CFU/g</Result><Judgment>적합</Judgment><TestMethod>KP 미생물한도시험</TestMethod></TestItem>
    <TestItem><Name>미생물한도 (진균)</Name><Specification>100 CFU/g 이하</Specification><Result>&lt; 10 CFU/g</Result><Judgment>적합</Judgment><TestMethod>KP 미생물한도시험</TestMethod></TestItem>
    <TestItem><Name>특정미생물 (대장균)</Name><Specification>불검출</Specification><Result>불검출</Result><Judgment>적합</Judgment><TestMethod>KP 특정미생물시험</TestMethod></TestItem>
  </TestResults>
  <RawMaterialInspection>
    <Material><Name>Rebamipide</Name><Supplier>Zhejiang Jiuzhou Pharma</Supplier><LotNumber>RM-2024-045</LotNumber><Specification>함량 99.0% 이상</Specification><Result>99.7%</Result><Judgment>적합</Judgment></Material>
    <Material><Name>Esomeprazole Mg Trihydrate</Name><Supplier>Hetero Labs</Supplier><LotNumber>ESO-B2024-08</LotNumber><Specification>함량 98.5% 이상</Specification><Result>99.2%</Result><Judgment>적합</Judgment></Material>
    <Material><Name>Eudragit L30D-55</Name><Supplier>Evonik Industries</Supplier><LotNumber>EU-B2024-12</LotNumber><Specification>고형분 28.5~31.5%</Specification><Result>30.1%</Result><Judgment>적합</Judgment></Material>
    <Material><Name>미결정 셀룰로오스</Name><Supplier>Asahi Kasei</Supplier><LotNumber>MC-2024-15</LotNumber><Specification>KP 규격 적합</Specification><Result>적합</Result><Judgment>적합</Judgment></Material>
    <Material><Name>경질무수규산</Name><Supplier>Cabot Corp.</Supplier><LotNumber>SA-2024-07</LotNumber><Specification>순도 99.0% 이상</Specification><Result>99.5%</Result><Judgment>적합</Judgment></Material>
    <Material><Name>스테아르산마그네슘</Name><Supplier>Peter Greven</Supplier><LotNumber>MS-2024-11</LotNumber><Specification>KP 규격 적합</Specification><Result>적합</Result><Judgment>적합</Judgment></Material>
  </RawMaterialInspection>
  <OverallJudgment>
    <Result>적합</Result>
    <Remarks>모든 검사항목이 규격에 적합하며, 출하 승인 가능함.</Remarks>
  </OverallJudgment>
</QualityTestReport>"""


def _generate_safety_report_offline(parsed_data: dict) -> str:
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<SafetyReport version="1.0" created_date="{date.today()}">
  <ReportInfo>
    <StudyID>OO-LAB-2024-002</StudyID>
    <ReportType>Integrated Safety Report</ReportType>
    <DrugName>OO-Gastro Tablet (Rebamipide/Esomeprazole Combination)</DrugName>
    <ReportingPeriod>January 2024 – December 2024</ReportingPeriod>
    <ReportDate>2025-02-15</ReportDate>
  </ReportInfo>
  <ExecutiveSummary>This integrated safety report summarizes the safety data from the Phase 3 clinical trial of OO-Gastro tablet in patients with erosive gastritis. A total of 260 patients were randomized (130 OO-Gastro, 130 esomeprazole alone) and 246 were included in the safety analysis set. The overall safety profile of OO-Gastro was favorable and comparable to esomeprazole monotherapy. No new safety signals were identified.</ExecutiveSummary>
  <StudyPopulation>
    <TotalSubjects>246</TotalSubjects>
    <TestGroupN>123</TestGroupN>
    <ControlGroupN>123</ControlGroupN>
    <MeanExposureDuration>54.2 days (test) / 55.1 days (control)</MeanExposureDuration>
  </StudyPopulation>
  <AdverseEvents>
    <OverallIncidence>OO-Gastro 31.5% (41/130), Esomeprazole 26.9% (35/130)</OverallIncidence>
    <BySOC>
      <SOC><Name>Nervous system disorders</Name><TestGroupRate>8.1%</TestGroupRate><ControlGroupRate>7.3%</ControlGroupRate><PreferredTerms>Headache (6.5% vs 5.7%)</PreferredTerms></SOC>
      <SOC><Name>Gastrointestinal disorders</Name><TestGroupRate>14.6%</TestGroupRate><ControlGroupRate>11.4%</ControlGroupRate><PreferredTerms>Diarrhea (4.9% vs 3.3%), Abdominal distension (4.1% vs 2.4%), Nausea (3.3% vs 2.4%), Constipation (2.4% vs 3.3%)</PreferredTerms></SOC>
      <SOC><Name>General disorders</Name><TestGroupRate>4.1%</TestGroupRate><ControlGroupRate>3.3%</ControlGroupRate><PreferredTerms>Fatigue (4.1% vs 3.3%)</PreferredTerms></SOC>
    </BySOC>
  </AdverseEvents>
  <SeriousAdverseEvents>
    <SAE><SubjectID>T-0067</SubjectID><Group>OO-Gastro</Group><Event>Acute cholecystitis</Event><Severity>Moderate</Severity><Causality>Unrelated</Causality><Outcome>Recovered</Outcome></SAE>
    <SAE><SubjectID>T-0098</SubjectID><Group>OO-Gastro</Group><Event>Pneumonia</Event><Severity>Moderate</Severity><Causality>Unrelated</Causality><Outcome>Recovered</Outcome></SAE>
    <SAE><SubjectID>C-0045</SubjectID><Group>Esomeprazole</Group><Event>Appendicitis</Event><Severity>Moderate</Severity><Causality>Unrelated</Causality><Outcome>Recovered</Outcome></SAE>
  </SeriousAdverseEvents>
  <LaboratoryFindings>
    <Parameter><Name>ALT</Name><BaselineValue>Normal range</BaselineValue><EndValue>Normal range</EndValue><Change>No clinically significant changes</Change><ClinicalSignificance>One transient elevation to 2.1x ULN at Week 4, normalized by Week 8</ClinicalSignificance></Parameter>
    <Parameter><Name>AST</Name><BaselineValue>Normal range</BaselineValue><EndValue>Normal range</EndValue><Change>No clinically significant changes</Change><ClinicalSignificance>None</ClinicalSignificance></Parameter>
    <Parameter><Name>Creatinine</Name><BaselineValue>Normal range</BaselineValue><EndValue>Normal range</EndValue><Change>No clinically significant changes</Change><ClinicalSignificance>None</ClinicalSignificance></Parameter>
  </LaboratoryFindings>
  <VitalSigns>
    <Parameter><Name>Systolic Blood Pressure</Name><BaselineValue>Normal range</BaselineValue><EndValue>Normal range</EndValue><Change>Minimal</Change></Parameter>
    <Parameter><Name>Diastolic Blood Pressure</Name><BaselineValue>Normal range</BaselineValue><EndValue>Normal range</EndValue><Change>Minimal</Change></Parameter>
    <Parameter><Name>Heart Rate</Name><BaselineValue>Normal range</BaselineValue><EndValue>Normal range</EndValue><Change>Minimal</Change></Parameter>
  </VitalSigns>
  <Conclusion>The safety profile of OO-Gastro tablet was favorable and consistent with the known safety profiles of the individual components. No new safety concerns were identified. The benefit-risk assessment supports continued development for the treatment of erosive gastritis.</Conclusion>
</SafetyReport>"""


OFFLINE_GENERATORS = {
    "clinical_trial_report": _generate_clinical_trial_offline,
    "research_note": _generate_research_note_offline,
    "quality_test": _generate_quality_test_offline,
    "safety_report": _generate_safety_report_offline,
}


def structure_document_offline(parsed_data: dict, document_category: str) -> dict:
    """오프라인 모드: 템플릿 기반 XML 생성 (Bedrock 호출 없음)"""
    generator = OFFLINE_GENERATORS.get(document_category)
    if not generator:
        raise ValueError(f"No offline generator for: {document_category}")
    xml_content = generator(parsed_data)
    return {
        "xml_content": xml_content,
        "model": "offline-template",
        "mode": "offline",
        "retries": 0,
    }
