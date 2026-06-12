import type { TaskProgressEvent } from '../types';
import { getIdToken } from '../auth/cognito';

const API_BASE = '/api';

export function subscribeTaskStatus(
  taskType: string,
  sessionId: string,
  onProgress: (event: TaskProgressEvent) => void,
  onComplete: (data: any) => void,
  onError: (error: string) => void,
): () => void {
  let es: EventSource | null = null;
  let closed = false;

  // EventSource doesn't support custom headers — pass token as query param
  const init = async () => {
    let url = `${API_BASE}/task/${taskType}/status/${sessionId}`;
    const token = await getIdToken();
    if (token) url += `?token=${encodeURIComponent(token)}`;

    if (closed) return;
    es = new EventSource(url);

    es.addEventListener('progress', (e: MessageEvent) => {
      try {
        onProgress(JSON.parse(e.data));
      } catch {
        // ignore parse errors
      }
    });

    es.addEventListener('complete', (e: MessageEvent) => {
      try {
        onComplete(JSON.parse(e.data));
      } catch {
        onComplete({});
      }
      es?.close();
    });

    es.addEventListener('error_event', (e: MessageEvent) => {
      try {
        const data = JSON.parse(e.data);
        onError(data.message || '처리 중 오류가 발생했습니다');
      } catch {
        onError('처리 중 오류가 발생했습니다');
      }
      es?.close();
    });

    es.onerror = () => {
      onError('서버 연결이 끊어졌습니다. 다시 시도해주세요.');
      es?.close();
    };
  };

  init();

  return () => {
    closed = true;
    es?.close();
  };
}
