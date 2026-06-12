import { Download, RotateCcw, Home } from 'lucide-react';
import { useNavigate } from 'react-router-dom';

interface Props {
  onDownload: () => void;
  onRetry: () => void;
  downloading?: boolean;
  downloadLabel?: string;
  extraButtons?: React.ReactNode;
}

export default function DownloadPanel({ onDownload, onRetry, downloading, downloadLabel, extraButtons }: Props) {
  const navigate = useNavigate();

  return (
    <div className="mt-8 flex flex-wrap items-center gap-3">
      <button
        onClick={onDownload}
        disabled={downloading}
        className="flex items-center gap-2 rounded-lg bg-primary px-6 py-3 text-sm font-medium text-white hover:bg-primary-hover transition-colors disabled:opacity-50"
      >
        <Download size={16} />
        {downloading ? '다운로드 중...' : (downloadLabel || 'Word 다운로드')}
      </button>
      {extraButtons}
      <button
        onClick={onRetry}
        className="flex items-center gap-2 rounded-lg border border-border px-4 py-3 text-sm font-medium text-text-secondary hover:bg-bg transition-colors"
      >
        <RotateCcw size={16} />
        다시 처리
      </button>
      <button
        onClick={() => navigate('/')}
        className="flex items-center gap-2 rounded-lg border border-border px-4 py-3 text-sm font-medium text-text-secondary hover:bg-bg transition-colors"
      >
        <Home size={16} />
        홈으로
      </button>
    </div>
  );
}
