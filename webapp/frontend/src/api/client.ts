// API base is relative so CloudFront /api/* routes to API Gateway in production,
// and the Vite dev-proxy forwards to the local uvicorn server during development.
const API_BASE = '/api';

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = {
    ...(options.headers as Record<string, string> || {}),
  };

  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || `HTTP ${res.status}`);
  }
  return res.json();
}

// ---------------------------------------------------------------------------
// PDF upload — supports both direct multipart upload (local dev) and
// presigned S3 upload (Lambda/production).
// ---------------------------------------------------------------------------

export async function uploadPdf(file: File): Promise<{
  session_id: string;
  filename: string;
  file_size: number;
  page_count: number;
  pages: import('../types').PageInfo[];
}> {
  // Try presigned upload flow first (Lambda mode).
  // The /api/pdf/presign endpoint only exists in S3 mode; if it returns 400
  // we fall back to direct multipart upload (local dev mode).
  try {
    const presignRes = await fetch(
      `${API_BASE}/pdf/presign?filename=${encodeURIComponent(file.name)}&content_type=application%2Fpdf`,
      { method: 'POST' },
    );

    if (presignRes.ok) {
      const { session_id, presigned_url } = await presignRes.json();

      // PUT file bytes directly to S3
      const putRes = await fetch(presigned_url, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/pdf' },
        body: file,
      });
      if (!putRes.ok) {
        throw new Error(`S3 upload failed: HTTP ${putRes.status}`);
      }

      // Confirm upload and get page info
      const confirmRes = await fetch(
        `${API_BASE}/pdf/${session_id}/confirm?filename=${encodeURIComponent(file.name)}`,
        { method: 'POST' },
      );
      if (!confirmRes.ok) {
        const err = await confirmRes.json().catch(() => ({ detail: confirmRes.statusText }));
        throw new Error(err.detail || `HTTP ${confirmRes.status}`);
      }
      return confirmRes.json();
    }
    // presign returned non-OK (e.g. 400 in local mode) → fall through to multipart
  } catch (e) {
    // Network error or explicit re-throw from S3 PUT — propagate
    if (e instanceof Error && e.message.startsWith('S3 upload failed')) throw e;
    // Otherwise fall through to multipart upload
  }

  // Direct multipart upload (local dev / non-S3 mode)
  const form = new FormData();
  form.append('file', file);
  const res = await fetch(`${API_BASE}/pdf/upload`, {
    method: 'POST',
    body: form,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || `HTTP ${res.status}`);
  }
  return res.json();
}

// ---------------------------------------------------------------------------
// Image URLs (used as <img src> or fetched directly)
// ---------------------------------------------------------------------------

export function pageImageUrl(sessionId: string, pageNum: number, dpi = 300) {
  return `${API_BASE}/pdf/${sessionId}/pages/${pageNum}?dpi=${dpi}`;
}

export function thumbnailUrl(sessionId: string, pageNum: number) {
  return `${API_BASE}/pdf/${sessionId}/pages/${pageNum}/thumbnail`;
}

export function cropImageUrl(sessionId: string, index: number) {
  return `${API_BASE}/export/${sessionId}/crop/${index}`;
}

// ---------------------------------------------------------------------------
// Structures
// ---------------------------------------------------------------------------

export async function detectStructures(sessionId: string, pageNum: number) {
  return request(`/structures/${sessionId}/detect?page_num=${pageNum}`, { method: 'POST' });
}

export async function cropStructure(
  sessionId: string,
  pageNum: number,
  bbox: { x: number; y: number; width: number; height: number },
  name: string,
) {
  return request(`/structures/${sessionId}/crop`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ page_num: pageNum, bbox, name }),
  });
}

export async function listStructures(sessionId: string) {
  return request(`/structures/${sessionId}`);
}

export async function describeStructure(sessionId: string, index: number) {
  return request(`/structures/${sessionId}/${index}/describe`, { method: 'POST' });
}

export async function describeAll(sessionId: string) {
  return request(`/structures/${sessionId}/describe-all`, { method: 'POST' });
}

export async function updateStructure(
  sessionId: string,
  index: number,
  data: { name?: string; bbox?: { x: number; y: number; width: number; height: number } },
) {
  return request(`/structures/${sessionId}/${index}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  });
}

export async function deleteStructure(sessionId: string, index: number) {
  return request(`/structures/${sessionId}/${index}`, { method: 'DELETE' });
}

// ---------------------------------------------------------------------------
// Export
// ---------------------------------------------------------------------------

export async function exportJson(sessionId: string) {
  return request(`/export/${sessionId}/json`);
}

/**
 * Download the ZIP export.
 *
 * In S3/Lambda mode the server returns ``{ download_url, filename }`` — we
 * redirect the browser to the presigned URL.  In local mode the server
 * streams the ZIP directly so we create an object URL.
 */
export async function downloadExportZip(sessionId: string): Promise<void> {
  const res = await fetch(`${API_BASE}/export/${sessionId}/zip`);
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || `HTTP ${res.status}`);
  }

  const contentType = res.headers.get('Content-Type') || '';

  if (contentType.includes('application/json')) {
    // S3 mode — server returned a presigned URL
    const { download_url, filename } = await res.json();
    const a = document.createElement('a');
    a.href = download_url;
    a.download = filename;
    a.click();
  } else {
    // Local mode — server streamed the ZIP
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `structures_${sessionId}.zip`;
    a.click();
    URL.revokeObjectURL(url);
  }
}

/** @deprecated Use downloadExportZip() instead. */
export function exportZipUrl(sessionId: string) {
  return `${API_BASE}/export/${sessionId}/zip`;
}
