import { useState } from 'react';
import { AlertTriangle, Save } from 'lucide-react';

interface Props {
  initialText: string;
  onSave: (text: string) => void;
  saving?: boolean;
}

export default function EditableText({ initialText, onSave, saving }: Props) {
  const [text, setText] = useState(initialText);
  const changed = text !== initialText;

  return (
    <div className="rounded-lg border border-warning/40 bg-warning/5">
      <div className="flex items-center gap-2 border-b border-warning/20 px-4 py-2.5 text-sm text-text-secondary">
        <AlertTriangle size={14} className="text-warning" />
        AI가 생성한 초안입니다. 내용을 검토하고 수정하세요.
      </div>
      <textarea
        value={text}
        onChange={(e) => setText(e.target.value)}
        className="w-full resize-y bg-transparent px-4 py-3 text-sm leading-relaxed text-text outline-none min-h-[200px]"
      />
      {changed && (
        <div className="flex justify-end border-t border-warning/20 px-4 py-2">
          <button
            onClick={() => onSave(text)}
            disabled={saving}
            className="flex items-center gap-1.5 rounded-lg bg-primary px-4 py-2 text-sm font-medium text-white hover:bg-primary-hover transition-colors disabled:opacity-50"
          >
            <Save size={14} />
            {saving ? '반영 중...' : '수정 내용 반영'}
          </button>
        </div>
      )}
    </div>
  );
}
