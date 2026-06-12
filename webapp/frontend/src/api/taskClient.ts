import { getIdToken } from '../auth/cognito';

const API_BASE = '/api';

async function authHeaders(): Promise<Record<string, string>> {
  const token = await getIdToken();
  return token ? { Authorization: `Bearer ${token}` } : {};
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const auth = await authHeaders();
  const headers = { ...auth, ...(options.headers || {}) };
  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || `HTTP ${res.status}`);
  }
  return res.json();
}

/** Upload multiple files for a task. Returns session_id. */
export async function uploadTaskFiles(
  taskType: string,
  files: Record<string, File>,
): Promise<{ session_id: string; files: { slot: string; filename: string; size: number }[] }> {
  const form = new FormData();
  for (const [slot, file] of Object.entries(files)) {
    form.append(slot, file);
  }
  const auth = await authHeaders();
  const res = await fetch(`${API_BASE}/task/${taskType}/upload`, {
    method: 'POST',
    body: form,
    headers: auth,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || `HTTP ${res.status}`);
  }
  return res.json();
}

/** Start pipeline execution. */
export async function runTask(
  taskType: string,
  sessionId: string,
  options?: { page_ranges?: string },
): Promise<{ status: string }> {
  return request(`/task/${taskType}/run`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ session_id: sessionId, ...options }),
  });
}

/** Get task result (summary + preview data). */
export async function getTaskResult(
  taskType: string,
  sessionId: string,
): Promise<any> {
  return request(`/task/${taskType}/result/${sessionId}`);
}

/** Download result file (Word or Mermaid). */
export async function downloadTaskResult(
  taskType: string,
  sessionId: string,
  format: string = 'docx',
): Promise<void> {
  const auth = await authHeaders();
  const res = await fetch(`${API_BASE}/task/${taskType}/download/${sessionId}?format=${format}`, {
    headers: auth,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || `HTTP ${res.status}`);
  }

  const contentType = res.headers.get('Content-Type') || '';
  if (contentType.includes('application/json')) {
    // S3 presigned URL mode
    const { download_url, filename } = await res.json();
    const a = document.createElement('a');
    a.href = download_url;
    a.download = filename;
    a.click();
  } else {
    // Direct stream mode
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const disposition = res.headers.get('Content-Disposition');
    const filenameMatch = disposition?.match(/filename="?([^"]+)"?/);
    const a = document.createElement('a');
    a.href = url;
    a.download = filenameMatch?.[1] || `result_${sessionId}.docx`;
    a.click();
    URL.revokeObjectURL(url);
  }
}

/** Get structure image URL with auth token. */
export async function getStructureImageUrl(
  taskType: string,
  sessionId: string,
  name: string,
): Promise<string> {
  const auth = await authHeaders();
  const res = await fetch(`${API_BASE}/task/${taskType}/structures/${sessionId}/${encodeURIComponent(name)}`, {
    headers: auth,
  });
  if (!res.ok) return '';
  const blob = await res.blob();
  return URL.createObjectURL(blob);
}

/** Update editable text and regenerate Word (task 3). */
export async function updateTaskResult(
  taskType: string,
  sessionId: string,
  editedText: string,
): Promise<any> {
  return request(`/task/${taskType}/result/${sessionId}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ edited_text: editedText }),
  });
}
