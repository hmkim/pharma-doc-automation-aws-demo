import { useState } from 'react';
import ResultSummary from '../shared/ResultSummary';
import DataTable from '../shared/DataTable';
import StructurePreview, { ORGANIC_NAMES } from './StructurePreview';

interface Props {
  result: any;
  taskType?: string;
  sessionId?: string;
}

const SECTION_TABS = [
  { key: 'organic', label: '유기 불순물' },
  { key: 'solvents', label: '잔류용매' },
  { key: 'inorganic', label: '무기 불순물' },
  { key: 'genotoxic', label: '유전독성 불순물' },
];

const ORGANIC_COLUMNS = [
  { key: 'name', label: '이름', width: '80px' },
  { key: 'chemical_name_ko', label: '화학명(한)' },
  { key: 'molecular_formula', label: '분자식', width: '120px' },
  { key: 'type_ko', label: '유형', width: '100px' },
  { key: 'acceptance_criteria_ko', label: '기준', width: '100px' },
];

const SOLVENT_COLUMNS = [
  { key: 'name', label: '용매명' },
  { key: 'class', label: 'USP 등급', width: '100px' },
  { key: 'limit', label: '한도', width: '100px' },
  { key: 'acceptance_criteria_ko', label: '기준(한)', width: '140px' },
  { key: 'analytical_method', label: '분석법', width: '120px' },
];

export default function ImpurityResult({ result, taskType, sessionId }: Props) {
  const [activeTab, setActiveTab] = useState('organic');
  const data = result?.previewData || {};
  const structures = data.structures || [];

  const summaryItems = [
    { label: '유기 불순물', value: `${data.organic?.length || 0}건` },
    { label: '잔류용매', value: `${data.residual_solvents?.length || 0}건` },
    { label: '무기 불순물', value: `${data.inorganic?.length || 0}건` },
    { label: '유전독성', value: `${data.genotoxic?.length || 0}건` },
    { label: '구조식 이미지', value: `${structures.length}장` },
  ];

  const columns = activeTab === 'organic' ? ORGANIC_COLUMNS : SOLVENT_COLUMNS;
  const rows = data[activeTab] || [];

  return (
    <div>
      <h2 className="mb-4 text-lg font-semibold text-text">처리 완료</h2>
      <ResultSummary items={summaryItems} />

      <div className="mt-6">
        <div className="flex gap-1 border-b border-border">
          {SECTION_TABS.map((tab) => (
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
              {data[tab.key]?.length > 0 && (
                <span className="ml-1.5 rounded-full bg-bg px-1.5 py-0.5 text-xs">
                  {data[tab.key].length}
                </span>
              )}
            </button>
          ))}
        </div>

        <div className="mt-4">
          <DataTable columns={columns} rows={rows} />
        </div>
      </div>

      {structures.length > 0 && taskType && sessionId && (
        <StructurePreview
          structures={structures}
          taskType={taskType}
          sessionId={sessionId}
          expectedNames={ORGANIC_NAMES}
        />
      )}
    </div>
  );
}
