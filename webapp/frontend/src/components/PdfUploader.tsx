import { useState, useRef } from 'react'
import type { UploadResponse } from '../types'
import { uploadPdf } from '../api/client'

interface Props {
  onUploaded: (data: UploadResponse) => void
}

export default function PdfUploader({ onUploaded }: Props) {
  const [dragging, setDragging] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const inputRef = useRef<HTMLInputElement>(null)

  async function handleFile(file: File) {
    if (!file.name.toLowerCase().endsWith('.pdf')) {
      setError('PDF 파일만 업로드 가능합니다')
      return
    }
    if (file.size > 50 * 1024 * 1024) {
      setError('파일 크기가 50MB를 초과합니다')
      return
    }

    setLoading(true)
    setError('')
    try {
      const data = await uploadPdf(file)
      onUploaded(data)
    } catch (e) {
      setError(e instanceof Error ? e.message : '업로드 실패')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div
      onDragOver={(e) => { e.preventDefault(); setDragging(true) }}
      onDragLeave={() => setDragging(false)}
      onDrop={(e) => {
        e.preventDefault()
        setDragging(false)
        const file = e.dataTransfer.files[0]
        if (file) handleFile(file)
      }}
      onClick={() => inputRef.current?.click()}
      style={{
        border: `3px dashed ${dragging ? '#1a73e8' : '#dadce0'}`,
        borderRadius: 16,
        padding: '60px 40px',
        textAlign: 'center',
        cursor: loading ? 'wait' : 'pointer',
        background: dragging ? '#e8f0fe' : '#fafafa',
        transition: 'all 0.2s',
      }}
    >
      <input
        ref={inputRef}
        type="file"
        accept=".pdf"
        style={{ display: 'none' }}
        onChange={(e) => {
          const file = e.target.files?.[0]
          if (file) handleFile(file)
        }}
      />

      {loading ? (
        <div>
          <div style={{ fontSize: 48, marginBottom: 16 }}>&#9203;</div>
          <p style={{ fontSize: 18, color: '#5f6368' }}>PDF 처리 중...</p>
        </div>
      ) : (
        <div>
          <div style={{ fontSize: 48, marginBottom: 16 }}>&#128196;</div>
          <p style={{ fontSize: 18, color: '#3c4043', fontWeight: 500 }}>
            PDF 파일을 드래그하거나 클릭하여 업로드
          </p>
          <p style={{ fontSize: 14, color: '#80868b', marginTop: 8 }}>
            최대 50MB, PDF 형식만 지원
          </p>
        </div>
      )}

      {error && (
        <p style={{ color: '#d93025', marginTop: 16, fontWeight: 500 }}>{error}</p>
      )}
    </div>
  )
}
