import { useEffect, useRef, useState } from 'react';
import { AlertTriangle, Play, ArrowLeft, ArrowRight } from 'lucide-react';
import { useTask } from '../../context/TaskContext';
import { TASK_CONFIGS } from '../../config/tasks';
import ProgressSteps from '../shared/ProgressSteps';

interface Props {
  onStart: (options?: { page_ranges?: string }) => void;
}

export default function Step2Processing({ onStart }: Props) {
  const { state, dispatch } = useTask();
  const { processing, taskType } = state;
  const config = TASK_CONFIGS[taskType];
  const timerRef = useRef<ReturnType<typeof setInterval>>();
  const [pageRanges, setPageRanges] = useState('');

  // Elapsed timer
  useEffect(() => {
    if (processing.status === 'running') {
      timerRef.current = setInterval(() => {
        dispatch({ type: 'TICK_ELAPSED' });
      }, 1000);
    }
    return () => clearInterval(timerRef.current);
  }, [processing.status, dispatch]);

  const minutes = Math.floor(processing.elapsedSeconds / 60);
  const seconds = processing.elapsedSeconds % 60;
  const isIdle = processing.status === 'idle';

  return (
    <div>
      {/* Idle state — show uploaded files summary + start button */}
      {isIdle && (
        <>
          <h2 className="mb-1 text-lg font-semibold text-text">AI 처리 시작</h2>
          <p className="mb-6 text-sm text-text-secondary">
            파일 업로드가 완료되었습니다. 아래 버튼을 눌러 AI 처리를 시작하세요.
          </p>

          <div className="mb-6 rounded-lg border border-border bg-card p-4">
            <h3 className="mb-3 text-sm font-medium text-text">업로드된 파일</h3>
            <ul className="space-y-1.5">
              {config.uploadSlots.map((slot) => {
                const file = state.files[slot.key]?.file;
                return (
                  <li key={slot.key} className="flex items-center gap-2 text-sm text-text-secondary">
                    <span className="inline-block h-1.5 w-1.5 rounded-full bg-success" />
                    <span className="font-medium text-text">{slot.label}:</span>
                    <span>{file?.name || '-'}</span>
                    {file && (
                      <span className="text-xs text-text-secondary">
                        ({(file.size / 1024).toFixed(0)} KB)
                      </span>
                    )}
                  </li>
                );
              })}
            </ul>
          </div>

          <div className="rounded-lg border border-border bg-card p-4 mb-6">
            <h3 className="mb-3 text-sm font-medium text-text">처리 단계 미리보기</h3>
            <ol className="space-y-1.5">
              {config.processingSteps.map((step, i) => (
                <li key={i} className="flex items-center gap-2 text-sm text-text-secondary">
                  <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-bg text-xs font-medium text-text-secondary">
                    {i + 1}
                  </span>
                  {step}
                </li>
              ))}
            </ol>
          </div>

          {/* Page range option for process-flow task */}
          {taskType === 'process-flow' && (
            <div className="mb-6 rounded-lg border border-border bg-card p-4">
              <h3 className="mb-2 text-sm font-medium text-text">문서 파싱 범위 (선택)</h3>
              <p className="mb-3 text-xs text-text-secondary">
                특정 페이지만 파싱하면 처리 시간을 크게 줄일 수 있습니다. 비워두면 전체 페이지를 파싱합니다.
              </p>
              <input
                type="text"
                value={pageRanges}
                onChange={(e) => setPageRanges(e.target.value)}
                placeholder="예: 7-12 또는 1-5,7-12"
                className="w-full rounded-lg border border-border bg-bg px-3 py-2 text-sm text-text placeholder:text-text-secondary/50 focus:border-primary focus:outline-none"
              />
            </div>
          )}

          {config.disclaimer && (
            <div className="mb-6 flex items-start gap-2 rounded-lg bg-warning/10 px-4 py-3 text-sm text-text">
              <AlertTriangle size={16} className="mt-0.5 shrink-0 text-warning" />
              {config.disclaimer}
            </div>
          )}

          <div className="flex items-center gap-3">
            <button
              onClick={() => dispatch({ type: 'SET_STEP', step: 1 })}
              className="flex items-center gap-1.5 rounded-lg border border-border px-4 py-2.5 text-sm text-text-secondary hover:bg-bg transition-colors"
            >
              <ArrowLeft size={16} />
              이전으로
            </button>
            <button
              onClick={() => onStart(pageRanges ? { page_ranges: pageRanges } : undefined)}
              className="flex items-center gap-2 rounded-lg bg-primary px-6 py-2.5 text-sm font-medium text-white hover:bg-primary/90 transition-colors"
            >
              <Play size={16} />
              AI 처리 시작
            </button>
          </div>
        </>
      )}

      {/* Running / Done / Error states */}
      {!isIdle && (
        <>
          <h2 className="mb-1 text-lg font-semibold text-text">
            {processing.status === 'done'
              ? '처리 완료'
              : processing.status === 'error'
              ? '처리 중 오류 발생'
              : 'AI가 문서를 처리하고 있습니다...'}
          </h2>

          {config.disclaimer && processing.status === 'running' && (
            <div className="mb-4 flex items-start gap-2 rounded-lg bg-warning/10 px-4 py-3 text-sm text-text">
              <AlertTriangle size={16} className="mt-0.5 shrink-0 text-warning" />
              {config.disclaimer}
            </div>
          )}

          <div className="mt-6">
            <ProgressSteps steps={processing.steps} />
          </div>

          {/* Progress bar */}
          <div className="mt-6">
            <div className="flex items-center justify-between text-xs text-text-secondary mb-1.5">
              <span>
                경과 시간: {minutes}분 {seconds.toString().padStart(2, '0')}초
              </span>
              <span>{processing.progress}%</span>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-bg">
              <div
                className={`h-full rounded-full transition-all duration-500 ${
                  processing.status === 'error' ? 'bg-error' : 'bg-primary'
                }`}
                style={{ width: `${processing.progress}%` }}
              />
            </div>
          </div>

          {processing.status === 'done' && state.result && (
            <div className="mt-6 flex items-center gap-3">
              <button
                onClick={() => dispatch({ type: 'SET_STEP', step: 3 })}
                className="flex items-center gap-2 rounded-lg bg-primary px-6 py-2.5 text-sm font-medium text-white hover:bg-primary/90 transition-colors"
              >
                결과 확인
                <ArrowRight size={16} />
              </button>
            </div>
          )}

          {processing.status === 'error' && processing.errorMessage && (
            <div className="mt-4 rounded-lg border border-error/30 bg-error/5 px-4 py-3 text-sm text-error">
              {processing.errorMessage}
            </div>
          )}

          {processing.status === 'error' && (
            <div className="mt-4 flex items-center gap-3">
              <button
                onClick={() => dispatch({ type: 'RESET' })}
                className="flex items-center gap-1.5 rounded-lg border border-border px-4 py-2.5 text-sm text-text-secondary hover:bg-bg transition-colors"
              >
                <ArrowLeft size={16} />
                처음부터 다시
              </button>
            </div>
          )}
        </>
      )}
    </div>
  );
}
