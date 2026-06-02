import type { Citation, Message, StatusResponse, UploadResponse } from './types';

const API_BASE = '/api';

export async function fetchStatus(): Promise<StatusResponse> {
  const res = await fetch(`${API_BASE}/status`);
  if (!res.ok) throw new Error(`Status request failed: ${res.status}`);
  return res.json();
}

export async function uploadPdf(file: File, signal?: AbortSignal): Promise<UploadResponse> {
  const fd = new FormData();
  fd.append('file', file);
  const res = await fetch(`${API_BASE}/upload`, {
    method: 'POST',
    body: fd,
    signal,
  });
  if (!res.ok) {
    const detail = await safeError(res);
    throw new Error(detail || `Upload failed: ${res.status}`);
  }
  return res.json();
}

export async function deleteDocument(name: string): Promise<StatusResponse> {
  const res = await fetch(`${API_BASE}/documents/${encodeURIComponent(name)}`, {
    method: 'DELETE',
  });
  if (!res.ok) throw new Error(`Delete failed: ${res.status}`);
  const data = await res.json();
  return {
    documents: data.documents ?? [],
    current_doc: data.documents?.[data.documents.length - 1] ?? null,
    reranker: false,
  };
}

export interface ChatStreamHandlers {
  onCitations?: (citations: Citation[]) => void;
  onToken: (text: string) => void;
  onDone?: () => void;
  onError?: (message: string) => void;
}

export async function streamChat(
  body: { message: string; history: { role: string; content: string }[]; doc?: string | null },
  handlers: ChatStreamHandlers,
  signal: AbortSignal,
): Promise<void> {
  const res = await fetch(`${API_BASE}/chat`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    signal,
  });

  if (!res.ok || !res.body) {
    const detail = await safeError(res);
    handlers.onError?.(detail || `Chat failed: ${res.status}`);
    return;
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    let sep: number;
    while ((sep = buffer.indexOf('\n\n')) !== -1) {
      const raw = buffer.slice(0, sep);
      buffer = buffer.slice(sep + 2);
      const event = parseSse(raw);
      if (!event) continue;
      dispatchEvent(event, handlers);
    }
  }
}

export function historyForApi(messages: Message[]): { role: string; content: string }[] {
  return messages
    .filter((m) => !m.error && m.content.trim().length > 0)
    .map((m) => ({ role: m.role, content: m.content }));
}

// ---------- internals ----------

interface SseEvent {
  event: string;
  data: unknown;
}

function parseSse(raw: string): SseEvent | null {
  let event = 'message';
  const dataLines: string[] = [];
  for (const line of raw.split('\n')) {
    if (line.startsWith('event:')) event = line.slice(6).trim();
    else if (line.startsWith('data:')) dataLines.push(line.slice(5).trim());
  }
  if (dataLines.length === 0) return null;
  const dataStr = dataLines.join('\n');
  try {
    return { event, data: JSON.parse(dataStr) };
  } catch {
    return { event, data: dataStr };
  }
}

function dispatchEvent(ev: SseEvent, handlers: ChatStreamHandlers): void {
  switch (ev.event) {
    case 'token':
      handlers.onToken((ev.data as { text: string }).text);
      break;
    case 'citations':
      handlers.onCitations?.(ev.data as Citation[]);
      break;
    case 'done':
      handlers.onDone?.();
      break;
    case 'error':
      handlers.onError?.((ev.data as { message?: string })?.message ?? 'unknown error');
      break;
  }
}

async function safeError(res: Response): Promise<string> {
  try {
    const data = await res.json();
    return data?.detail ?? '';
  } catch {
    return '';
  }
}
