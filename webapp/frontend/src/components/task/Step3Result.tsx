import { useState } from 'react';
import { Clock, Download } from 'lucide-react';
import { useTask } from '../../context/TaskContext';
import { downloadTaskResult } from '../../api/taskClient';
import DownloadPanel from '../shared/DownloadPanel';
import ImpurityResult from '../results/ImpurityResult';
import ProcessFlowResult from '../results/ProcessFlowResult';
import StabilityResult from '../results/StabilityResult';

export default function Step3Result() {
  const { state, dispatch } = useTask();
  const { result, taskType, sessionId, processing } = state;
  const [downloading, setDownloading] = useState(false);
  const [downloadingMmd, setDownloadingMmd] = useState(false);

  if (!result) return null;

  const elapsed = processing.elapsedSeconds;
  const minutes = Math.floor(elapsed / 60);
  const seconds = elapsed % 60;

  async function handleDownload() {
    if (!sessionId) return;
    setDownloading(true);
    try {
      await downloadTaskResult(taskType, sessionId);
    } catch (e) {
      alert(e instanceof Error ? e.message : '다운로드 실패');
    } finally {
      setDownloading(false);
    }
  }

  async function handleDownloadMermaid() {
    if (!sessionId) return;
    setDownloadingMmd(true);
    try {
      await downloadTaskResult(taskType, sessionId, 'mmd');
    } catch (e) {
      alert(e instanceof Error ? e.message : '다운로드 실패');
    } finally {
      setDownloadingMmd(false);
    }
  }

  function handleRetry() {
    dispatch({ type: 'RESET' });
  }

  function handleResultUpdate(updated: any) {
    dispatch({ type: 'SET_RESULT', result: { ...result, ...updated } });
  }

  const isProcessFlow = taskType === 'process-flow';

  return (
    <div>
      {taskType === 'impurity' && (
        <ImpurityResult result={result} taskType={taskType} sessionId={sessionId || ''} />
      )}
      {isProcessFlow && <ProcessFlowResult result={result} />}
      {taskType === 'stability' && (
        <StabilityResult
          result={result}
          sessionId={sessionId || ''}
          onResultUpdate={handleResultUpdate}
        />
      )}

      {elapsed > 0 && (
        <div className="mt-4 flex items-center gap-2 rounded-lg bg-bg px-4 py-3 text-sm text-text-secondary">
          <Clock size={14} className="shrink-0" />
          AI 처리 시간: {minutes > 0 ? `${minutes}분 ` : ''}{seconds.toString().padStart(2, '0')}초
        </div>
      )}

      <div className="mt-4 rounded-lg bg-primary/5 px-4 py-3 text-sm text-text-secondary">
        전문가 검토 후 사용을 권장합니다.
      </div>

      <DownloadPanel
        onDownload={handleDownload}
        onRetry={handleRetry}
        downloading={downloading}
        extraButtons={isProcessFlow ? (
          <button
            onClick={handleDownloadMermaid}
            disabled={downloadingMmd}
            className="flex items-center gap-2 rounded-lg border border-primary px-4 py-3 text-sm font-medium text-primary hover:bg-primary/5 transition-colors disabled:opacity-50"
          >
            <Download size={16} />
            {downloadingMmd ? '다운로드 중...' : 'Mermaid 다운로드'}
          </button>
        ) : undefined}
      />
    </div>
  );
}
