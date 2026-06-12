import { useState } from 'react';
import { AlertTriangle, Check } from 'lucide-react';
import ResultSummary from '../shared/ResultSummary';
import DataTable from '../shared/DataTable';
import MermaidDiagram from './MermaidDiagram';

interface Props {
  result: any;
}

const MATERIAL_COLUMNS = [
  { key: 'category', label: '구분', width: '80px' },
  { key: 'name', label: '원료명' },
  { key: 'spec', label: '규격', width: '60px' },
  { key: 'amount_per_tab', label: '허가량(/Tab)', width: '110px' },
  { key: 'amount_per_batch', label: '사용량(/Batch)', width: '120px' },
];

const STEP_COLUMNS = [
  { key: 'name', label: '공정 단계', width: '120px' },
  { key: 'equipment', label: '장비명', width: '160px' },
  { key: '_parameters', label: '공정 조건' },
  { key: '_materials_in', label: '투입원료' },
  { key: '_controls', label: '관리항목', width: '120px' },
];

type TabKey = 'diagram' | 'steps' | 'materials';

export default function ProcessFlowResult({ result }: Props) {
  const [activeTab, setActiveTab] = useState<TabKey>('diagram');
  const data = result?.previewData || {};
  const processData = data.process_data || {};
  const parseStats = data.parse_stats || data.ocr_stats || {};
  const verification = data.verification || {};
  const mermaidDiagram = data.mermaid_diagram || '';

  const steps = processData.steps || [];
  const materials = processData.materials || [];

  const summaryItems = [
    { label: '공정 단계', value: `${steps.length}개` },
    { label: '원료 목록', value: `${materials.length}종` },
    { label: 'Document Parse', value: parseStats.element_count ? `${parseStats.page_count}p / ${parseStats.element_count}요소` : `${parseStats.page_count || '-'}p` },
    { label: '소요시간', value: parseStats.elapsed_sec ? `${Math.round(parseStats.elapsed_sec)}초` : '-' },
  ];

  // Flatten step data for DataTable
  const stepRows = steps.map((s: any) => ({
    name: s.name || '-',
    equipment: s.equipment || '-',
    _parameters: s.parameters
      ? Object.entries(s.parameters).map(([k, v]) => `${k}: ${v}`).join('\n')
      : '-',
    _materials_in: s.materials_in?.join('\n') || '-',
    _controls: s.controls?.join('\n') || '-',
  }));

  const tabs: { key: TabKey; label: string; count?: number }[] = [
    { key: 'diagram', label: '공정 흐름도' },
    { key: 'steps', label: '공정 단계', count: steps.length },
    { key: 'materials', label: '원료 목록', count: materials.length },
  ];

  return (
    <div>
      <h2 className="mb-4 text-lg font-semibold text-text">처리 완료</h2>

      {/* Product info */}
      {(processData.product_name || processData.document_number) && (
        <div className="mb-4 rounded-lg border border-border bg-bg/50 px-4 py-3">
          <div className="flex flex-wrap gap-x-6 gap-y-1 text-sm">
            {processData.product_name && (
              <span><span className="text-text-secondary">제품명:</span> <span className="font-medium text-text">{processData.product_name}</span></span>
            )}
            {processData.document_number && (
              <span><span className="text-text-secondary">문서번호:</span> <span className="font-medium text-text">{processData.document_number}</span></span>
            )}
            {processData.batch_size && (
              <span><span className="text-text-secondary">배치크기:</span> <span className="font-medium text-text">{processData.batch_size}</span></span>
            )}
          </div>
        </div>
      )}

      <ResultSummary items={summaryItems} />

      {/* Tabs */}
      <div className="mt-6">
        <div className="flex gap-1 border-b border-border">
          {tabs.map((tab) => (
            <button
              key={tab.key}
              onClick={() => setActiveTab(tab.key)}
              className={`px-4 py-2 text-sm font-medium transition-colors ${
                activeTab === tab.key
                  ? 'border-b-2 border-primary text-primary'
                  : 'text-text-secondary hover:text-text'
              }`}
            >
              {tab.label}
              {tab.count !== undefined && (
                <span className="ml-1.5 rounded-full bg-bg px-1.5 py-0.5 text-xs">
                  {tab.count}
                </span>
              )}
            </button>
          ))}
        </div>

        <div className="mt-4">
          {activeTab === 'diagram' && (
            mermaidDiagram ? (
              <MermaidDiagram mermaidText={mermaidDiagram} />
            ) : (
              <div className="py-8 text-center text-sm text-text-secondary">
                Mermaid 다이어그램 데이터가 없습니다.
              </div>
            )
          )}
          {activeTab === 'steps' && (
            <DataTable
              columns={STEP_COLUMNS}
              rows={stepRows}
              renderCell={(key, value) => {
                if (key === '_parameters' || key === '_materials_in' || key === '_controls') {
                  return (
                    <span className="whitespace-pre-line text-xs leading-relaxed">
                      {value || '-'}
                    </span>
                  );
                }
                return value ?? '-';
              }}
            />
          )}
          {activeTab === 'materials' && (
            <DataTable columns={MATERIAL_COLUMNS} rows={materials} />
          )}
        </div>
      </div>

      {/* Verification */}
      {verification.issues?.length > 0 && (
        <div className="mt-4 rounded-lg border border-warning/30 bg-warning/5 px-4 py-3">
          <div className="flex items-center gap-2 text-sm font-medium text-warning">
            <AlertTriangle size={14} />
            검증 경고 ({verification.issues.length}건)
          </div>
          <ul className="mt-2 space-y-1">
            {verification.issues.map((issue: string, i: number) => (
              <li key={i} className="text-xs text-text-secondary">- {issue}</li>
            ))}
          </ul>
        </div>
      )}
      {verification.pass && (
        <div className="mt-4 flex items-center gap-2 rounded-lg border border-success/30 bg-success/5 px-4 py-3 text-sm text-success">
          <Check size={14} />
          문서 검증 통과
        </div>
      )}
    </div>
  );
}
