import { useState } from 'react'
import type { Structure } from '../types'
import { cropImageUrl, downloadExportZip, exportJson } from '../api/client'

interface Props {
  sessionId: string
  structures: Structure[]
  onStructuresChange: (structures: Structure[]) => void
  filename: string
}

export default function ExportPanel({ sessionId, structures, filename }: Props) {
  const [exportData, setExportData] = useState<object | null>(null)

  async function handlePreview() {
    try {
      const data = await exportJson(sessionId) as object
      setExportData(data)
    } catch (e) {
      alert(e instanceof Error ? e.message : 'JSON 생성 실패')
    }
  }

  function handleDownloadZip() {
    downloadExportZip(sessionId).catch((e) => {
      alert(e instanceof Error ? e.message : 'ZIP 다운로드 실패')
    })
  }

  return (
    <div>
      <h2 style={{ marginBottom: 16 }}>결과 확인 & 내보내기</h2>
      <p style={{ color: '#5f6368', marginBottom: 16 }}>
        원본: <strong>{filename}</strong> | 구조식: <strong>{structures.length}개</strong>
      </p>

      {/* Action buttons */}
      <div style={{ display: 'flex', gap: 12, marginBottom: 24 }}>
        <button
          onClick={handlePreview}
          style={{
            padding: '10px 24px', borderRadius: 8, border: '1px solid #dadce0',
            background: '#fff', fontSize: 14, cursor: 'pointer',
          }}
        >
          JSON 미리보기
        </button>
        <button
          onClick={handleDownloadZip}
          style={{
            padding: '10px 24px', borderRadius: 8, border: 'none',
            background: '#1a73e8', color: '#fff', fontSize: 14, cursor: 'pointer',
          }}
        >
          ZIP 다운로드
        </button>
      </div>

      {/* Structures table */}
      <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 14 }}>
        <thead>
          <tr style={{ background: '#f8f9fa', borderBottom: '2px solid #dadce0' }}>
            <th style={{ padding: 10, textAlign: 'left' }}>구조식</th>
            <th style={{ padding: 10, textAlign: 'left' }}>이름</th>
            <th style={{ padding: 10, textAlign: 'left' }}>페이지</th>
            <th style={{ padding: 10, textAlign: 'left' }}>크기</th>
          </tr>
        </thead>
        <tbody>
          {structures.map((s) => (
            <tr key={s.index} style={{ borderBottom: '1px solid #e8eaed' }}>
              <td style={{ padding: 8 }}>
                <img
                  src={cropImageUrl(sessionId, s.index)}
                  alt={s.name}
                  style={{ width: 80, height: 80, objectFit: 'contain', background: '#f8f9fa', borderRadius: 4 }}
                  crossOrigin="anonymous"
                />
              </td>
              <td style={{ padding: 8, fontWeight: 500 }}>{s.name}</td>
              <td style={{ padding: 8, color: '#5f6368' }}>{s.page + 1}</td>
              <td style={{ padding: 8, color: '#5f6368' }}>
                {s.bbox ? `${Math.round(s.bbox.width)} × ${Math.round(s.bbox.height)} px` : '-'}
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      {/* JSON Preview */}
      {exportData && (
        <div style={{ marginTop: 24 }}>
          <h3>structures.json 미리보기</h3>
          <pre style={{
            background: '#1e1e1e', color: '#d4d4d4', padding: 16,
            borderRadius: 8, overflow: 'auto', maxHeight: 400, fontSize: 12,
          }}>
            {JSON.stringify(exportData, null, 2)}
          </pre>
        </div>
      )}
    </div>
  )
}
