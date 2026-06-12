import { ArrowRight } from 'lucide-react';
import { useTask } from '../../context/TaskContext';
import { TASK_CONFIGS } from '../../config/tasks';
import FileDropzone from '../shared/FileDropzone';

interface Props {
  onNext: () => void;
  isUploading?: boolean;
}

export default function Step1Upload({ onNext, isUploading = false }: Props) {
  const { state, dispatch } = useTask();
  const config = TASK_CONFIGS[state.taskType];

  const allRequired = config.uploadSlots
    .filter((s) => s.required)
    .every((s) => state.files[s.key]?.file !== null);

  const canProceed = allRequired && !isUploading;

  return (
    <div>
      <h2 className="mb-1 text-lg font-semibold text-text">파일 업로드</h2>
      <p className="mb-6 text-sm text-text-secondary">
        {config.title}에 필요한 파일을 업로드하세요.
      </p>

      <div className="space-y-2">
        {config.uploadSlots.map((slot, i) => (
          <FileDropzone
            key={slot.key}
            slot={{ ...slot, label: `${i + 1}. ${slot.label}` }}
            file={state.files[slot.key]?.file || null}
            error={state.files[slot.key]?.error || null}
            onFileSelect={(file: File) =>
              dispatch({ type: 'SET_FILE', slot: slot.key, file })
            }
            onFileClear={() => dispatch({ type: 'CLEAR_FILE', slot: slot.key })}
          />
        ))}
      </div>

      <div className="mt-8 flex justify-end">
        <button
          onClick={onNext}
          disabled={!canProceed}
          className={`flex items-center gap-2 rounded-lg px-6 py-3 text-sm font-medium text-white transition-colors ${
            canProceed
              ? 'bg-primary hover:bg-primary-hover cursor-pointer'
              : 'bg-border cursor-not-allowed'
          }`}
        >
          {isUploading ? '업로드 중...' : state.sessionId ? '다음 단계' : '업로드 및 다음'}
          <ArrowRight size={16} />
        </button>
      </div>
    </div>
  );
}
