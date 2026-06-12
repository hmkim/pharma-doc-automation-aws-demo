import { useState } from 'react';
import ResultSummary from '../shared/ResultSummary';
import DataTable from '../shared/DataTable';
import EditableText from '../shared/EditableText';
import { updateTaskResult } from '../../api/taskClient';

interface Props {
  result: any;
  sessionId: string;
  onResultUpdate: (updated: any) => void;
}

const STABILITY_COLUMNS = [
  { key: 'condition', label: '시험 조건' },
  { key: 'duration', label: '기간', width: '100px' },
  { key: 'impurity_total', label: '유연물질 합계', width: '120px' },
  { key: 'verdict', label: '판정', width: '80px' },
];

export default function StabilityResult({ result, sessionId, onResultUpdate }: Props) {
  const [saving, setSaving] = useState(false);
  const data = result?.previewData || {};
  const summary = result?.summary || {};

  const summaryItems = [
    { label: '시험 조건', value: `${data.stabilityData?.length || 0}개` },
    { label: '사용기한', value: summary.shelf_life || '-' },
    { label: '통계 저장수명', value: summary.statistical_shelf_life || '-' },
  ];

  async function handleSaveText(editedText: string) {
    setSaving(true);
    try {
      const updated = await updateTaskResult('stability', sessionId, editedText);
      onResultUpdate(updated);
    } finally {
      setSaving(false);
    }
  }

  return (
    <div>
      <h2 className="mb-4 text-lg font-semibold text-text">처리 완료</h2>
      <ResultSummary items={summaryItems} />

      <div className="mt-6">
        <h3 className="mb-3 text-sm font-semibold text-text-secondary">
          안정성 데이터 요약
        </h3>
        {data.stabilityData?.length > 0 ? (
          <DataTable
            columns={STABILITY_COLUMNS}
            rows={data.stabilityData}
            renderCell={(key, value) => {
              if (key === 'verdict') {
                const isPass = value === '적합';
                return (
                  <span
                    className={`rounded-full px-2 py-0.5 text-xs font-medium ${
                      isPass
                        ? 'bg-success/10 text-success'
                        : 'bg-error/10 text-error'
                    }`}
                  >
                    {value}
                  </span>
                );
              }
              return value;
            }}
          />
        ) : (
          <div className="rounded-lg border border-border bg-card px-4 py-6 text-center text-sm text-text-secondary">
            안정성 데이터를 처리하지 못했습니다. 입력 파일을 확인 후 다시 시도해주세요.
          </div>
        )}
      </div>

      {result?.editableText && (
        <div className="mt-6">
          <h3 className="mb-3 text-sm font-semibold text-text-secondary">
            사용기한 고찰
          </h3>
          <EditableText
            initialText={result.editableText}
            onSave={handleSaveText}
            saving={saving}
          />
        </div>
      )}
    </div>
  );
}
