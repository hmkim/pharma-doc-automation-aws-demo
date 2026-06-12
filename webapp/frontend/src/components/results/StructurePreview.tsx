import { useState, useEffect } from 'react';
import { ChevronDown, ChevronUp, Check, AlertTriangle, X, ZoomIn } from 'lucide-react';
import { getStructureImageUrl } from '../../api/taskClient';

interface StructureMeta {
  name: string;
  key: string;
  size: number;
}

interface Props {
  structures: StructureMeta[];
  taskType: string;
  sessionId: string;
  expectedNames: string[];
}

const ORGANIC_NAMES = ['EPG8', 'TOS4', 'Beta Furanose', '5-Di THF', '6-Di THF', 'R-isomer', 'L-Proline'];

export default function StructurePreview({ structures, taskType, sessionId, expectedNames }: Props) {
  const [open, setOpen] = useState(true);
  const [imageUrls, setImageUrls] = useState<Record<string, string>>({});
  const [modalImage, setModalImage] = useState<{ name: string; url: string } | null>(null);

  const mapped = new Set(structures.map((s) => s.name));
  const matchedCount = expectedNames.filter((n) => mapped.has(n)).length;

  useEffect(() => {
    let cancelled = false;
    async function loadImages() {
      const urls: Record<string, string> = {};
      for (const s of structures) {
        if (cancelled) break;
        const url = await getStructureImageUrl(taskType, sessionId, s.name);
        if (url) urls[s.name] = url;
      }
      if (!cancelled) setImageUrls(urls);
    }
    loadImages();
    return () => {
      cancelled = true;
      Object.values(imageUrls).forEach(URL.revokeObjectURL);
    };
  }, [structures, taskType, sessionId]);

  return (
    <div className="mt-6 rounded-lg border border-border">
      <button
        onClick={() => setOpen(!open)}
        className="flex w-full items-center justify-between px-4 py-3 text-left hover:bg-bg/50 transition-colors"
      >
        <div className="flex items-center gap-2">
          <h3 className="text-sm font-semibold text-text">구조식 이미지 매핑 결과</h3>
          <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${
            matchedCount === expectedNames.length
              ? 'bg-success/10 text-success'
              : 'bg-warning/10 text-warning'
          }`}>
            {matchedCount}/{expectedNames.length}
          </span>
        </div>
        {open ? <ChevronUp size={16} className="text-text-secondary" /> : <ChevronDown size={16} className="text-text-secondary" />}
      </button>

      {open && (
        <div className="border-t border-border px-4 py-4">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
            {expectedNames.map((name) => {
              const found = mapped.has(name);
              const url = imageUrls[name];

              return (
                <div
                  key={name}
                  className={`group relative overflow-hidden rounded-lg border transition-colors ${
                    found ? 'border-border bg-white' : 'border-dashed border-border/60 bg-bg/30'
                  }`}
                >
                  {/* Image area */}
                  <div className="flex h-32 items-center justify-center bg-white">
                    {found && url ? (
                      <img
                        src={url}
                        alt={`${name} structure`}
                        className="max-h-full max-w-full object-contain p-2"
                      />
                    ) : found ? (
                      <div className="text-xs text-text-secondary">로딩 중...</div>
                    ) : (
                      <div className="text-xs text-text-secondary/50">미검출</div>
                    )}
                    {/* Zoom button */}
                    {found && url && (
                      <button
                        onClick={() => setModalImage({ name, url })}
                        className="absolute right-1.5 top-1.5 rounded-md bg-black/50 p-1 text-white opacity-0 transition-opacity group-hover:opacity-100"
                      >
                        <ZoomIn size={14} />
                      </button>
                    )}
                  </div>

                  {/* Label */}
                  <div className={`flex items-center gap-1.5 border-t px-2.5 py-1.5 ${
                    found ? 'border-border' : 'border-border/40'
                  }`}>
                    {found ? (
                      <Check size={12} className="shrink-0 text-success" />
                    ) : (
                      <AlertTriangle size={12} className="shrink-0 text-warning" />
                    )}
                    <span className={`text-xs font-medium truncate ${
                      found ? 'text-text' : 'text-text-secondary/60'
                    }`}>
                      {name}
                    </span>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Full-size modal */}
      {modalImage && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-8"
          onClick={() => setModalImage(null)}
        >
          <div
            className="relative max-h-[85vh] max-w-[85vw] overflow-auto rounded-xl bg-white p-6 shadow-xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="mb-3 flex items-center justify-between">
              <h4 className="text-sm font-semibold text-text">{modalImage.name}</h4>
              <button
                onClick={() => setModalImage(null)}
                className="rounded-md p-1 hover:bg-bg transition-colors"
              >
                <X size={16} className="text-text-secondary" />
              </button>
            </div>
            <img
              src={modalImage.url}
              alt={`${modalImage.name} structure`}
              className="max-h-[75vh] max-w-full object-contain"
            />
          </div>
        </div>
      )}
    </div>
  );
}

export { ORGANIC_NAMES };
