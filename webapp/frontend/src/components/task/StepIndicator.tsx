import { Check } from 'lucide-react';
import type { CurrentStep } from '../../types';

const STEP_LABELS = ['파일 업로드', 'AI 처리', '결과 확인'];

export default function StepIndicator({
  currentStep,
  onStepClick,
  canNavigate,
  hasResult,
}: {
  currentStep: CurrentStep;
  onStepClick: (step: CurrentStep) => void;
  canNavigate: boolean;
  hasResult?: boolean;
}) {
  return (
    <div className="mb-8 flex items-center gap-2">
      {STEP_LABELS.map((label, i) => {
        const stepNum = (i + 1) as CurrentStep;
        const isDone = stepNum < currentStep || (stepNum === 3 && !!hasResult);
        const isCurrent = stepNum === currentStep;
        const clickable = canNavigate && (stepNum === 1 || isDone || isCurrent);

        return (
          <div key={stepNum} className="flex items-center gap-2">
            {i > 0 && (
              <div
                className={`h-px w-8 ${
                  isDone || isCurrent ? 'bg-primary' : 'bg-border'
                }`}
              />
            )}
            <button
              onClick={() => clickable && onStepClick(stepNum)}
              disabled={!clickable}
              className={`flex items-center gap-2 rounded-full px-4 py-2 text-sm font-medium transition-colors ${
                isCurrent
                  ? 'bg-primary text-white'
                  : isDone
                  ? 'bg-primary/10 text-primary'
                  : 'bg-bg text-text-secondary'
              } ${clickable ? 'cursor-pointer hover:opacity-80' : 'cursor-default'}`}
            >
              {isDone ? (
                <Check size={14} />
              ) : (
                <span className="flex h-5 w-5 items-center justify-center rounded-full bg-white/20 text-xs">
                  {stepNum}
                </span>
              )}
              {label}
            </button>
          </div>
        );
      })}
    </div>
  );
}
