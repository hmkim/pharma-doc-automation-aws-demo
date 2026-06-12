import { Check, Loader2, Circle, AlertCircle } from 'lucide-react';
import type { ProcessingStep } from '../../types';

export default function ProgressSteps({ steps }: { steps: ProcessingStep[] }) {
  return (
    <div className="space-y-3">
      {steps.map((step, i) => (
        <div key={i} className="flex items-start gap-3">
          <div className="mt-0.5">
            {step.status === 'done' && (
              <div className="flex h-5 w-5 items-center justify-center rounded-full bg-success text-white">
                <Check size={12} />
              </div>
            )}
            {step.status === 'running' && (
              <Loader2 size={20} className="animate-spin text-primary" />
            )}
            {step.status === 'pending' && (
              <Circle size={20} className="text-border" />
            )}
            {step.status === 'error' && (
              <AlertCircle size={20} className="text-error" />
            )}
          </div>
          <div className="flex-1">
            <p
              className={`text-sm ${
                step.status === 'running'
                  ? 'font-medium text-text'
                  : step.status === 'done'
                  ? 'text-text-secondary'
                  : step.status === 'error'
                  ? 'text-error font-medium'
                  : 'text-text-secondary/60'
              }`}
            >
              {step.label}
            </p>
            {step.detail && (
              <p className="mt-0.5 text-xs text-text-secondary">{step.detail}</p>
            )}
          </div>
        </div>
      ))}
    </div>
  );
}
