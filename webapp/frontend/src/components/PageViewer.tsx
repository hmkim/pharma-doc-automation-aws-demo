import { useState, useRef, useCallback, useEffect } from 'react'
import ReactCrop from 'react-image-crop'
import type { Crop, PixelCrop } from 'react-image-crop'
import 'react-image-crop/dist/ReactCrop.css'
import type { PageInfo, Structure } from '../types'
import { pageImageUrl, detectStructures, cropStructure, updateStructure, listStructures } from '../api/client'

interface Props {
  sessionId: string
  pages: PageInfo[]
  currentPage: number
  onPageChange: (page: number) => void
  structures: Structure[]
  onStructuresChange: (structures: Structure[]) => void
  editingStructure?: Structure | null
  onEditDone?: () => void
}

export default function PageViewer({
  sessionId, pages, currentPage, onPageChange,
  structures, onStructuresChange,
  editingStructure, onEditDone,
}: Props) {
  const [crop, setCrop] = useState<Crop>()
  const [detecting, setDetecting] = useState(false)
  const [cropping, setCropping] = useState(false)
  const [cropName, setCropName] = useState('')
  const [editMode, setEditMode] = useState(false)
  const imgRef = useRef<HTMLImageElement>(null)

  // When editingStructure is set, navigate to its page and load bbox as crop
  useEffect(() => {
    if (!editingStructure || !imgRef.current) return
    onPageChange(editingStructure.page)
    setEditMode(true)
    setCropName(editingStructure.name)
  }, [editingStructure])

  // Once page image loads with correct page, set the crop region from bbox
  function handleImageLoad() {
    if (!editingStructure || !editMode || !imgRef.current) return
    if (editingStructure.page !== currentPage) return

    const img = imgRef.current
    const scaleX = img.width / img.naturalWidth
    const scaleY = img.height / img.naturalHeight
    const bbox = editingStructure.bbox

    setCrop({
      unit: 'px',
      x: bbox.x * scaleX,
      y: bbox.y * scaleY,
      width: bbox.width * scaleX,
      height: bbox.height * scaleY,
    })
  }

  const handleDetect = useCallback(async () => {
    setDetecting(true)
    try {
      const result = await detectStructures(sessionId, currentPage) as { structures: Structure[] }
      onStructuresChange([...structures, ...result.structures])
    } catch (e) {
      alert(e instanceof Error ? e.message : '자동 감지 실패')
    } finally {
      setDetecting(false)
    }
  }, [sessionId, currentPage, structures, onStructuresChange])

  const handleCrop = useCallback(async () => {
    if (!crop || !imgRef.current) return

    const img = imgRef.current
    const scaleX = img.naturalWidth / img.width
    const scaleY = img.naturalHeight / img.height

    const pixelCrop: PixelCrop = {
      unit: 'px',
      x: Math.round((crop.x || 0) * scaleX),
      y: Math.round((crop.y || 0) * scaleY),
      width: Math.round((crop.width || 0) * scaleX),
      height: Math.round((crop.height || 0) * scaleY),
    }

    if (pixelCrop.width < 10 || pixelCrop.height < 10) {
      alert('크롭 영역이 너무 작습니다')
      return
    }

    setCropping(true)
    try {
      if (editMode && editingStructure) {
        // Update existing structure's bbox
        await updateStructure(sessionId, editingStructure.index, {
          name: cropName || editingStructure.name,
          bbox: { x: pixelCrop.x, y: pixelCrop.y, width: pixelCrop.width, height: pixelCrop.height },
        })
        const result = await listStructures(sessionId) as { structures: Structure[] }
        onStructuresChange(result.structures)
        setEditMode(false)
        setCrop(undefined)
        setCropName('')
        onEditDone?.()
      } else {
        // Create new structure
        const name = cropName || `structure_${structures.length + 1}`
        const result = await cropStructure(
          sessionId, currentPage,
          { x: pixelCrop.x, y: pixelCrop.y, width: pixelCrop.width, height: pixelCrop.height },
          name,
        ) as Structure
        onStructuresChange([...structures, result])
        setCrop(undefined)
        setCropName('')
      }
    } catch (e) {
      alert(e instanceof Error ? e.message : editMode ? '수정 실패' : '크롭 실패')
    } finally {
      setCropping(false)
    }
  }, [sessionId, currentPage, crop, cropName, structures, onStructuresChange, editMode, editingStructure, onEditDone])

  function handleCancelEdit() {
    setEditMode(false)
    setCrop(undefined)
    setCropName('')
    onEditDone?.()
  }

  return (
    <div>
      {/* Page navigation */}
      <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 12 }}>
        <button
          onClick={() => onPageChange(Math.max(0, currentPage - 1))}
          disabled={currentPage === 0}
          style={{ padding: '6px 16px', borderRadius: 6, border: '1px solid #dadce0', cursor: 'pointer' }}
        >
          ← 이전
        </button>
        <span style={{ fontWeight: 500 }}>
          페이지 {currentPage + 1} / {pages.length}
        </span>
        <button
          onClick={() => onPageChange(Math.min(pages.length - 1, currentPage + 1))}
          disabled={currentPage >= pages.length - 1}
          style={{ padding: '6px 16px', borderRadius: 6, border: '1px solid #dadce0', cursor: 'pointer' }}
        >
          다음 →
        </button>

        <div style={{ marginLeft: 'auto', display: 'flex', gap: 8 }}>
          <button
            onClick={handleDetect}
            disabled={detecting}
            style={{
              padding: '6px 16px', borderRadius: 6, border: 'none',
              background: '#34a853', color: '#fff', cursor: detecting ? 'wait' : 'pointer',
            }}
          >
            {detecting ? '감지 중...' : '자동 감지'}
          </button>
        </div>
      </div>

      {/* Edit mode banner */}
      {editMode && editingStructure && (
        <div style={{
          display: 'flex', gap: 8, marginBottom: 8, padding: '8px 12px',
          background: '#fff3e0', borderRadius: 8, alignItems: 'center', border: '1px solid #ffcc80',
        }}>
          <span style={{ fontWeight: 500, color: '#e65100' }}>
            "{editingStructure.name}" 영역 수정 중
          </span>
          <span style={{ flex: 1 }} />
          <button
            onClick={handleCancelEdit}
            style={{
              padding: '4px 12px', borderRadius: 6, border: '1px solid #dadce0',
              background: '#fff', fontSize: 13, cursor: 'pointer',
            }}
          >
            취소
          </button>
        </div>
      )}

      {/* Crop name input + save */}
      {crop && (crop.width ?? 0) > 5 && (
        <div style={{ display: 'flex', gap: 8, marginBottom: 8, alignItems: 'center' }}>
          <input
            type="text"
            placeholder="구조식 이름 (예: EPG8)"
            value={cropName}
            onChange={(e) => setCropName(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter') handleCrop() }}
            style={{ flex: 1, padding: '6px 12px', borderRadius: 6, border: '1px solid #dadce0' }}
          />
          <button
            onClick={handleCrop}
            disabled={cropping}
            style={{
              padding: '6px 20px', borderRadius: 6, border: 'none',
              background: editMode ? '#ff9800' : '#1a73e8', color: '#fff',
              cursor: cropping ? 'wait' : 'pointer',
            }}
          >
            {cropping ? '저장 중...' : editMode ? '영역 수정 저장' : '크롭 저장'}
          </button>
        </div>
      )}

      {/* Page image with crop tool */}
      <div style={{ border: '1px solid #dadce0', borderRadius: 8, overflow: 'hidden', background: '#fff' }}>
        <ReactCrop crop={crop} onChange={setCrop}>
          <img
            ref={imgRef}
            src={pageImageUrl(sessionId, currentPage)}
            alt={`Page ${currentPage + 1}`}
            style={{ maxWidth: '100%', display: 'block' }}
            crossOrigin="anonymous"
            onLoad={handleImageLoad}
          />
        </ReactCrop>
      </div>

      <p style={{ fontSize: 13, color: '#80868b', marginTop: 8 }}>
        드래그하여 구조식 영역을 선택하세요. 자동 감지 버튼으로 Bedrock Vision이 구조식을 자동 인식합니다.
      </p>
    </div>
  )
}
