import { useEffect, useRef, useState, useCallback } from 'react';
import {
  TransformWrapper,
  TransformComponent,
  useControls,
} from 'react-zoom-pan-pinch';
import {
  AlertTriangle,
  ZoomIn,
  ZoomOut,
  Maximize2,
  Download,
  Image as ImageIcon,
  Code2,
} from 'lucide-react';

interface Props {
  mermaidText: string;
  onEdit?: (text: string) => void; // reserved for future editing feature
}

let mermaidInitialized = false;

export default function MermaidDiagram({ mermaidText }: Props) {
  const containerRef = useRef<HTMLDivElement>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [svgString, setSvgString] = useState<string>('');
  const [showSource, setShowSource] = useState(false);

  // Render Mermaid to SVG
  useEffect(() => {
    if (!mermaidText) return;

    let cancelled = false;

    async function renderDiagram() {
      setLoading(true);
      setError(null);

      try {
        const mermaid = (await import('mermaid')).default;

        if (!mermaidInitialized) {
          mermaid.initialize({
            startOnLoad: false,
            theme: 'base',
            themeVariables: {
              fontFamily: '"Noto Sans KR", "Pretendard", sans-serif',
              fontSize: '14px',
            },
            flowchart: {
              htmlLabels: true,
              curve: 'basis',
              padding: 15,
              nodeSpacing: 30,
              rankSpacing: 40,
            },
            securityLevel: 'loose',
          });
          mermaidInitialized = true;
        }

        const id = `mermaid-${Date.now()}`;
        const { svg, bindFunctions } = await mermaid.render(id, mermaidText);

        if (!cancelled) {
          setSvgString(svg);

          // After SVG is set, bind interactive functions
          requestAnimationFrame(() => {
            if (containerRef.current && bindFunctions) {
              bindFunctions(containerRef.current);
            }
          });
        }
      } catch (e) {
        if (!cancelled) {
          setError(e instanceof Error ? e.message : 'Mermaid 렌더링 실패');
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    }

    renderDiagram();
    return () => { cancelled = true; };
  }, [mermaidText]);

  // Insert SVG into container once available
  useEffect(() => {
    if (!svgString || !containerRef.current) return;
    containerRef.current.innerHTML = svgString;
    const svgEl = containerRef.current.querySelector('svg');
    if (svgEl) {
      svgEl.removeAttribute('height');
      svgEl.removeAttribute('width');
      svgEl.style.width = '100%';
      svgEl.style.height = 'auto';
      svgEl.style.maxWidth = 'none';
    }
  }, [svgString]);

  // --- Export handlers ---
  const handleExportSvg = useCallback(() => {
    if (!svgString) return;
    const blob = new Blob([svgString], { type: 'image/svg+xml;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'process_flow.svg';
    a.click();
    URL.revokeObjectURL(url);
  }, [svgString]);

  const handleExportPng = useCallback(() => {
    if (!svgString) return;

    const img = new window.Image();
    const svgBlob = new Blob([svgString], { type: 'image/svg+xml;charset=utf-8' });
    const url = URL.createObjectURL(svgBlob);

    img.onload = () => {
      const scale = 2; // HiDPI / Retina
      const canvas = document.createElement('canvas');
      canvas.width = img.naturalWidth * scale;
      canvas.height = img.naturalHeight * scale;
      const ctx = canvas.getContext('2d');
      if (!ctx) return;
      ctx.fillStyle = '#ffffff';
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.scale(scale, scale);
      ctx.drawImage(img, 0, 0);
      canvas.toBlob((blob) => {
        if (!blob) return;
        const pngUrl = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = pngUrl;
        a.download = 'process_flow.png';
        a.click();
        URL.revokeObjectURL(pngUrl);
      }, 'image/png');
      URL.revokeObjectURL(url);
    };

    img.src = url;
  }, [svgString]);

  if (error) {
    return (
      <div className="rounded-lg border border-warning/30 bg-warning/5 p-4">
        <div className="flex items-center gap-2 text-sm font-medium text-warning">
          <AlertTriangle size={14} />
          다이어그램 렌더링 실패
        </div>
        <p className="mt-2 text-xs text-text-secondary">{error}</p>
        <details className="mt-3">
          <summary className="cursor-pointer text-xs text-text-secondary hover:text-text">
            Mermaid 소스 코드 보기
          </summary>
          <pre className="mt-2 max-h-64 overflow-auto rounded bg-bg p-3 text-xs font-mono text-text-secondary">
            {mermaidText}
          </pre>
        </details>
      </div>
    );
  }

  return (
    <div className="relative">
      {loading && (
        <div className="flex items-center justify-center py-12 text-sm text-text-secondary">
          다이어그램 렌더링 중...
        </div>
      )}

      {!loading && svgString && (
        <>
          <TransformWrapper
            initialScale={1}
            minScale={0.2}
            maxScale={5}
            centerOnInit
            wheel={{ step: 0.08 }}
            doubleClick={{ mode: 'reset' }}
            panning={{ velocityDisabled: true }}
          >
            <Toolbar
              onExportSvg={handleExportSvg}
              onExportPng={handleExportPng}
              onToggleSource={() => setShowSource((s) => !s)}
              showSource={showSource}
            />
            <TransformComponent
              wrapperStyle={{
                width: '100%',
                height: '70vh',
                border: '1px solid var(--color-border, #e5e7eb)',
                borderRadius: '0.5rem',
                background: '#ffffff',
              }}
              contentStyle={{
                width: '100%',
                height: '100%',
              }}
            >
              <div ref={containerRef} style={{ padding: '16px' }} />
            </TransformComponent>
          </TransformWrapper>

          {showSource && (
            <details open className="mt-3">
              <summary className="cursor-pointer text-xs font-medium text-text-secondary hover:text-text">
                Mermaid 소스 코드
              </summary>
              <pre className="mt-2 max-h-80 overflow-auto rounded-lg border border-border bg-bg p-4 text-xs font-mono text-text-secondary leading-relaxed">
                {mermaidText}
              </pre>
            </details>
          )}
        </>
      )}
    </div>
  );
}

// --- Toolbar component (inside TransformWrapper to access controls) ---

function Toolbar({
  onExportSvg,
  onExportPng,
  onToggleSource,
  showSource,
}: {
  onExportSvg: () => void;
  onExportPng: () => void;
  onToggleSource: () => void;
  showSource: boolean;
}) {
  const { zoomIn, zoomOut, resetTransform, centerView } = useControls();

  return (
    <div className="mb-2 flex flex-wrap items-center gap-1">
      {/* Zoom controls */}
      <div className="flex items-center gap-0.5 rounded-lg border border-border bg-card p-0.5">
        <button
          onClick={() => zoomOut(0.3)}
          className="rounded p-1.5 text-text-secondary hover:bg-bg hover:text-text transition-colors"
          title="축소 (−)"
        >
          <ZoomOut size={15} />
        </button>
        <button
          onClick={() => resetTransform()}
          className="rounded px-2 py-1 text-xs text-text-secondary hover:bg-bg hover:text-text transition-colors"
          title="원본 크기 (더블클릭)"
        >
          리셋
        </button>
        <button
          onClick={() => zoomIn(0.3)}
          className="rounded p-1.5 text-text-secondary hover:bg-bg hover:text-text transition-colors"
          title="확대 (+)"
        >
          <ZoomIn size={15} />
        </button>
        <div className="mx-0.5 h-4 w-px bg-border" />
        <button
          onClick={() => centerView(0.9)}
          className="rounded p-1.5 text-text-secondary hover:bg-bg hover:text-text transition-colors"
          title="화면에 맞추기"
        >
          <Maximize2 size={15} />
        </button>
      </div>

      {/* Separator */}
      <div className="h-4 w-px bg-border mx-1" />

      {/* Export controls */}
      <div className="flex items-center gap-0.5 rounded-lg border border-border bg-card p-0.5">
        <button
          onClick={onExportPng}
          className="flex items-center gap-1 rounded px-2 py-1.5 text-xs text-text-secondary hover:bg-bg hover:text-text transition-colors"
          title="PNG 이미지로 저장"
        >
          <ImageIcon size={14} />
          PNG
        </button>
        <button
          onClick={onExportSvg}
          className="flex items-center gap-1 rounded px-2 py-1.5 text-xs text-text-secondary hover:bg-bg hover:text-text transition-colors"
          title="SVG 파일로 저장"
        >
          <Download size={14} />
          SVG
        </button>
      </div>

      {/* Separator */}
      <div className="h-4 w-px bg-border mx-1" />

      {/* Source toggle */}
      <button
        onClick={onToggleSource}
        className={`flex items-center gap-1 rounded-lg border px-2 py-1.5 text-xs transition-colors ${
          showSource
            ? 'border-primary bg-primary/5 text-primary'
            : 'border-border text-text-secondary hover:bg-bg hover:text-text'
        }`}
        title="Mermaid 소스 코드 보기"
      >
        <Code2 size={14} />
        소스
      </button>

      {/* Usage hint */}
      <span className="ml-2 text-xs text-text-secondary hidden sm:inline">
        드래그: 이동 · 스크롤: 확대/축소 · 더블클릭: 리셋
      </span>
    </div>
  );
}
