import { useNavigate } from 'react-router-dom';
import { FileText, GitBranch, BarChart3, ArrowRight } from 'lucide-react';
import type { TaskConfig } from '../../config/tasks';

const ICONS: Record<string, React.ElementType> = {
  FileText,
  GitBranch,
  BarChart3,
};

export default function TaskCard({ config }: { config: TaskConfig }) {
  const navigate = useNavigate();
  const Icon = ICONS[config.icon] || FileText;
  const disabled = config.disabled ?? false;

  const handleClick = () => {
    if (disabled) return;
    navigate(`/task/${config.type}`);
  };

  return (
    <div
      onClick={handleClick}
      className={`group flex flex-col rounded-xl border p-6 shadow-sm transition-all ${
        disabled
          ? 'cursor-default border-border bg-card/60 opacity-60'
          : 'cursor-pointer border-border bg-card hover:border-primary hover:shadow-md'
      }`}
    >
      <div className="mb-4 flex items-center gap-3">
        <div
          className={`flex h-12 w-12 items-center justify-center rounded-lg ${
            disabled ? 'bg-text-secondary/10 text-text-secondary' : 'bg-primary/10 text-primary'
          }`}
        >
          <Icon size={24} />
        </div>
        {disabled && (
          <span className="rounded-full bg-text-secondary/10 px-2.5 py-1 text-xs font-medium text-text-secondary">
            준비 중
          </span>
        )}
      </div>

      <h3 className="mb-2 text-lg font-semibold text-text">{config.title}</h3>
      <p className="mb-4 flex-1 text-sm leading-relaxed text-text-secondary">
        {disabled && config.disabledMessage
          ? config.disabledMessage
          : config.description}
      </p>

      <div className="mb-4 flex gap-3 text-xs text-text-secondary">
        <span className="rounded-full bg-bg px-2.5 py-1">
          입력: {config.inputSummary}
        </span>
        <span className="rounded-full bg-bg px-2.5 py-1">
          출력: {config.outputSummary}
        </span>
      </div>

      {disabled ? (
        <div className="text-sm text-text-secondary">
          곧 제공됩니다
        </div>
      ) : (
        <div className="flex items-center gap-1 text-sm font-medium text-primary group-hover:gap-2 transition-all">
          시작하기
          <ArrowRight size={16} />
        </div>
      )}
    </div>
  );
}
