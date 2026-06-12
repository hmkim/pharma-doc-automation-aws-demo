export type TaskType = 'impurity' | 'process-flow' | 'stability';

export interface UploadSlot {
  key: string;
  label: string;
  description: string;
  accept: string;
  required: boolean;
}

export interface TaskConfig {
  type: TaskType;
  title: string;
  description: string;
  icon: string;
  inputSummary: string;
  outputSummary: string;
  uploadSlots: UploadSlot[];
  processingSteps: string[];
  disclaimer?: string;
  disabled?: boolean;
  disabledMessage?: string;
}

export const TASK_CONFIGS: Record<TaskType, TaskConfig> = {
  impurity: {
    type: 'impurity',
    title: '불순물 추출·번역',
    description: '텍스트 PDF에서 불순물 데이터를 추출하고 한글로 번역하여 Word 양식에 자동 기재합니다.',
    icon: 'FileText',
    inputSummary: 'PDF + Word',
    outputSummary: 'Word',
    uploadSlots: [
      {
        key: 'source_pdf',
        label: '원료 불순물 PDF',
        description: '텍스트 기반 PDF (예: 32s3)',
        accept: '.pdf',
        required: true,
      },
      {
        key: 'template_word',
        label: '불순물 양식 Word',
        description: '.docx 형식의 결과 기재 양식',
        accept: '.docx',
        required: true,
      },
    ],
    processingSteps: [
      'PDF 문서 분석',
      '유기 불순물 데이터 추출',
      '잔류용매 데이터 추출',
      '무기 불순물 데이터 추출',
      '유전독성 불순물 데이터 추출',
      '구조식 이미지 매핑',
      'Word 문서 생성',
      '결과 검증',
    ],
  },
  'process-flow': {
    type: 'process-flow',
    title: '공정 흐름도 작성',
    description: '공정 밸리데이션 보고서에서 파라미터를 추출하여 제조공정도를 자동 생성합니다.',
    icon: 'GitBranch',
    inputSummary: 'PDF + Word',
    outputSummary: 'Mermaid + Word',
    uploadSlots: [
      {
        key: 'source_pdf',
        label: '공정 밸리데이션 보고서 PDF',
        description: '이미지 기반 PDF (예: PV-OTT-08)',
        accept: '.pdf',
        required: true,
      },
      {
        key: 'reference_word',
        label: '예시 문서 (공정도 참조)',
        description: '.docx 형식, 공정 흐름도 템플릿 포함 (선택)',
        accept: '.docx',
        required: false,
      },
    ],
    processingSteps: [
      '공정 보고서 문서 파싱',
      '참조 문서 분석',
      '공정 파라미터 추출 (AI)',
      '데이터 매핑',
      '제조공정도 생성',
    ],
  },
  stability: {
    type: 'stability',
    title: '안정성 데이터 해석·고찰',
    description: '안정성 데이터를 해석하고 통계분석 결과로 사용기한 고찰을 자동 작성합니다.',
    icon: 'BarChart3',
    inputSummary: 'PDF + Word + Excel',
    outputSummary: 'Word',
    uploadSlots: [
      {
        key: 'source_pdf',
        label: '안정성 결과 보고서 PDF',
        description: '이미지 기반 PDF',
        accept: '.pdf',
        required: true,
      },
      {
        key: 'template_word',
        label: '결과 기재 양식 Word',
        description: '.docx 형식 (예: 32p8 양식)',
        accept: '.docx',
        required: true,
      },
      {
        key: 'stats_excel',
        label: '통계분석 결과 Excel',
        description: '.xlsx 형식 (Minitab 등)',
        accept: '.xlsx',
        required: true,
      },
    ],
    processingSteps: [
      '안정성 보고서 OCR 분석',
      '안정성 데이터 테이블 추출',
      'Excel 통계분석 결과 파싱',
      '데이터 해석 및 Word 초안 생성',
      '사용기한 고찰 문단 생성',
      '최종 Word 문서 작성',
    ],
    disclaimer:
      '식약처 고시 제2019-132호에 따른 고찰이 자동 생성됩니다. 반드시 전문가 검토 후 사용하세요.',
  },
};

export const TASK_LIST = Object.values(TASK_CONFIGS);
