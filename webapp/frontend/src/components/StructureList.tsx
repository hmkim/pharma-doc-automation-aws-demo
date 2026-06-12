import { useState, useEffect } from 'react'
import type { Structure } from '../types'
import { cropImageUrl, deleteStructure, updateStructure, listStructures } from '../api/client'

interface Props {
  sessionId: string
  structures: Structure[]
  onStructuresChange: (structures: Structure[]) => void
  onEditStructure?: (structure: Structure) => void
}

export default function StructureList({ sessionId, structures, onStructuresChange, onEditStructure }: Props) {
  const [editingIdx, setEditingIdx] = useState<number | null>(null)
  const [editName, setEditName] = useState('')
  const [previewIdx, setPreviewIdx] = useState<number | null>(null)
  const [cacheKey, setCacheKey] = useState(Date.now())

  useEffect(() => {
    setCacheKey(Date.now())
  }, [structures])

  async function handleDelete(index: number) {
    if (!confirm(`구조식 #${index + 1}을 삭제하시겠습니까?`)) return
    try {
      await deleteStructure(sessionId, index)
      const result = await listStructures(sessionId) as { structures: Structure[] }
      onStructuresChange(result.structures)
    } catch (e) {
      alert(e instanceof Error ? e.message : '삭제 실패')
    }
  }

  async function handleRename(index: number) {
    if (!editName.trim()) return
    try {
      await updateStructure(sessionId, index, { name: editName.trim() })
      const result = await listStructures(sessionId) as { structures: Structure[] }
      onStructuresChange(result.structures)
      setEditingIdx(null)
    } catch (e) {
      alert(e instanceof Error ? e.message : '이름 변경 실패')
    }
  }

  if (structures.length === 0) {
    return (
      <div style={{ padding: 24, textAlign: 'center', color: '#80868b', border: '1px solid #dadce0', borderRadius: 8 }}>
        <p>감지된 구조식이 없습니다.</p>
        <p style={{ fontSize: 13 }}>자동 감지를 실행하거나<br />페이지에서 직접 영역을 선택하세요.</p>
      </div>
    )
  }

  const previewStructure = previewIdx !== null ? structures.find(s => s.index === previewIdx) : null

  return (
    <div>
      <h3 style={{ margin: '0 0 12px', fontSize: 16 }}>
        구조식 목록 ({structures.length}개)
      </h3>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
        {structures.map((s) => (
          <div
            key={s.index}
            style={{
              display: 'flex', alignItems: 'center', gap: 8,
              padding: 8, border: '1px solid #dadce0', borderRadius: 8, background: '#fff',
            }}
          >
            <img
              src={`${cropImageUrl(sessionId, s.index)}?t=${cacheKey}`}
              alt={s.name}
              style={{ width: 60, height: 60, objectFit: 'contain', borderRadius: 4, background: '#f8f9fa', cursor: 'pointer' }}
              crossOrigin="anonymous"
              onClick={() => setPreviewIdx(s.index)}
              title="클릭하여 크게 보기"
            />
            <div style={{ flex: 1, minWidth: 0 }}>
              {editingIdx === s.index ? (
                <div style={{ display: 'flex', gap: 4 }}>
                  <input
                    value={editName}
                    onChange={(e) => setEditName(e.target.value)}
                    onKeyDown={(e) => { if (e.key === 'Enter') handleRename(s.index) }}
                    style={{ flex: 1, padding: '2px 6px', borderRadius: 4, border: '1px solid #1a73e8' }}
                    autoFocus
                  />
                  <button onClick={() => handleRename(s.index)} style={{ padding: '2px 8px', fontSize: 12 }}>&#10003;</button>
                  <button onClick={() => setEditingIdx(null)} style={{ padding: '2px 8px', fontSize: 12 }}>&#10005;</button>
                </div>
              ) : (
                <div
                  onClick={() => { setEditingIdx(s.index); setEditName(s.name) }}
                  style={{ fontWeight: 500, cursor: 'pointer' }}
                  title="클릭하여 이름 편집"
                >
                  {s.name}
                </div>
              )}
              <div style={{ fontSize: 12, color: '#80868b' }}>
                p.{s.page + 1} | {Math.round(s.size / 1024)}KB
                {s.description && ' | 설명 있음'}
              </div>
            </div>
            {onEditStructure && (
              <button
                onClick={() => onEditStructure(s)}
                style={{
                  padding: '4px 8px', border: 'none', background: 'none',
                  color: '#1a73e8', cursor: 'pointer', fontSize: 14,
                }}
                title="영역 수정"
              >
                &#9998;
              </button>
            )}
            <button
              onClick={() => handleDelete(s.index)}
              style={{
                padding: '4px 8px', border: 'none', background: 'none',
                color: '#d93025', cursor: 'pointer', fontSize: 18,
              }}
              title="삭제"
            >
              &#128465;
            </button>
          </div>
        ))}
      </div>

      {/* Image Preview Modal */}
      {previewStructure && (
        <div
          onClick={() => setPreviewIdx(null)}
          style={{
            position: 'fixed', top: 0, left: 0, right: 0, bottom: 0,
            background: 'rgba(0,0,0,0.7)', display: 'flex', alignItems: 'center', justifyContent: 'center',
            zIndex: 1000, cursor: 'pointer',
          }}
        >
          <div
            onClick={(e) => e.stopPropagation()}
            style={{
              background: '#fff', borderRadius: 12, padding: 20, maxWidth: '80vw', maxHeight: '80vh',
              display: 'flex', flexDirection: 'column', alignItems: 'center', cursor: 'default',
            }}
          >
            <div style={{ display: 'flex', justifyContent: 'space-between', width: '100%', marginBottom: 12 }}>
              <h3 style={{ margin: 0 }}>{previewStructure.name}</h3>
              <button
                onClick={() => setPreviewIdx(null)}
                style={{ border: 'none', background: 'none', fontSize: 24, cursor: 'pointer', color: '#5f6368' }}
              >
                &times;
              </button>
            </div>
            <img
              src={`${cropImageUrl(sessionId, previewStructure.index)}?t=${cacheKey}`}
              alt={previewStructure.name}
              style={{ maxWidth: '75vw', maxHeight: '65vh', objectFit: 'contain', borderRadius: 8, background: '#f8f9fa' }}
              crossOrigin="anonymous"
            />
            <div style={{ marginTop: 12, fontSize: 13, color: '#5f6368', textAlign: 'center' }}>
              페이지 {previewStructure.page + 1} | {previewStructure.bbox.width} x {previewStructure.bbox.height}px | {Math.round(previewStructure.size / 1024)}KB
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
