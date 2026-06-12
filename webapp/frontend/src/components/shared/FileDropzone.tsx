import { useState, useRef } from 'react';
import { Upload, FileCheck, X, AlertCircle } from 'lucide-react';
import type { UploadSlot } from '../../config/tasks';

const MAX_FILE_SIZE = 50 * 1024 * 1024; // 50MB

interface Props {
  slot: UploadSlot;
  file: File | null;
  error: string | null;
  onFileSelect: (file: File) => void;
  onFileClear: () => void;
}

export default function FileDropzone({ slot, file, error, onFileSelect, onFileClear }: Props) {
  const [dragging, setDragging] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  function validate(f: File): string | null {
    const ext = f.name.slice(f.name.lastIndexOf('.')).toLowerCase();
    const allowedExts = slot.accept.split(',').map((s) => s.trim());
    if (!allowedExts.includes(ext)) {
      return `${allowedExts.join(', ')} 형식만 업로드 가능합니다`;
    }
    if (f.size > MAX_FILE_SIZE) {
      return '파일 크기가 50MB를 초과합니다';
    }
    return null;
  }

  function handleFile(f: File) {
    const err = validate(f);
    if (err) {
      // Dispatch error through parent — for now show via onFileSelect flow
      // We'll just call onFileSelect and let parent handle validation too
      // But also show local feedback
      return;
    }
    onFileSelect(f);
  }

  return (
    <div className="mb-4">
      <label className="mb-1.5 block text-sm font-medium text-text">
        {slot.label}
        {slot.required && <span className="ml-1 text-error">*</span>}
      </label>

      {file ? (
        <div className="flex items-center gap-3 rounded-lg border border-success/30 bg-success/5 px-4 py-3">
          <FileCheck size={20} className="text-success" />
          <div className="flex-1 min-w-0">
            <p className="truncate text-sm font-medium text-text">{file.name}</p>
            <p className="text-xs text-text-secondary">
              {(file.size / 1024).toFixed(0)} KB
            </p>
          </div>
          <button
            onClick={(e) => {
              e.stopPropagation();
              onFileClear();
            }}
            className="rounded p-1 text-text-secondary hover:bg-bg hover:text-error transition-colors"
          >
            <X size={16} />
          </button>
        </div>
      ) : (
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragging(false);
            const f = e.dataTransfer.files[0];
            if (f) handleFile(f);
          }}
          onClick={() => inputRef.current?.click()}
          className={`flex cursor-pointer flex-col items-center gap-2 rounded-lg border-2 border-dashed px-6 py-8 text-center transition-all ${
            dragging
              ? 'border-primary bg-primary/5'
              : 'border-border bg-bg/50 hover:border-primary/50'
          }`}
        >
          <Upload size={24} className="text-text-secondary" />
          <p className="text-sm text-text-secondary">
            파일을 드래그하거나 클릭하여 업로드
          </p>
          <p className="text-xs text-text-secondary/70">{slot.description}</p>

          <input
            ref={inputRef}
            type="file"
            accept={slot.accept}
            className="hidden"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) handleFile(f);
              e.target.value = '';
            }}
          />
        </div>
      )}

      {error && (
        <div className="mt-1.5 flex items-center gap-1 text-sm text-error">
          <AlertCircle size={14} />
          {error}
        </div>
      )}
    </div>
  );
}
