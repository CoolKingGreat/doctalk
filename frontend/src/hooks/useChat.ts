import { useCallback, useEffect, useRef, useState } from 'react';
import { historyForApi, streamChat } from '../api';
import type { Citation, Message } from '../types';

const STORAGE_KEY = 'aistudy.messages.v1';

function loadStored(): Message[] {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed as Message[];
  } catch {
    return [];
  }
}

export interface ChatController {
  messages: Message[];
  sending: boolean;
  send: (message: string, doc: string | null) => Promise<void>;
  stop: () => void;
  reset: () => void;
}

export function useChat(): ChatController {
  const [messages, setMessages] = useState<Message[]>(() => loadStored());
  const [sending, setSending] = useState(false);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(messages));
    } catch {
      /* storage quota - ignore */
    }
  }, [messages]);

  const send = useCallback(
    async (text: string, doc: string | null) => {
      const trimmed = text.trim();
      if (!trimmed || sending) return;

      const userMsg: Message = { id: rid(), role: 'user', content: trimmed };
      const assistantId = rid();
      const aiMsg: Message = { id: assistantId, role: 'assistant', content: '' };

      const prior = [...messages, userMsg];
      setMessages([...prior, aiMsg]);
      setSending(true);

      const controller = new AbortController();
      abortRef.current = controller;

      try {
        await streamChat(
          {
            message: trimmed,
            history: historyForApi(messages),
            doc: doc ?? undefined,
          },
          {
            onCitations: (cits: Citation[]) => {
              setMessages((cur) =>
                cur.map((m) => (m.id === assistantId ? { ...m, citations: cits } : m)),
              );
            },
            onToken: (chunk: string) => {
              setMessages((cur) =>
                cur.map((m) =>
                  m.id === assistantId ? { ...m, content: m.content + chunk } : m,
                ),
              );
            },
            onError: (msg: string) => {
              setMessages((cur) =>
                cur.map((m) =>
                  m.id === assistantId
                    ? { ...m, content: msg, error: true }
                    : m,
                ),
              );
            },
          },
          controller.signal,
        );
      } catch (err) {
        if ((err as Error).name === 'AbortError') {
          setMessages((cur) =>
            cur.map((m) =>
              m.id === assistantId
                ? { ...m, content: (m.content || '') + '\n\n_(stopped)_' }
                : m,
            ),
          );
        } else {
          setMessages((cur) =>
            cur.map((m) =>
              m.id === assistantId
                ? { ...m, content: (err as Error).message, error: true }
                : m,
            ),
          );
        }
      } finally {
        setSending(false);
        abortRef.current = null;
      }
    },
    [messages, sending],
  );

  const stop = useCallback(() => {
    abortRef.current?.abort();
  }, []);

  const reset = useCallback(() => {
    abortRef.current?.abort();
    setMessages([]);
  }, []);

  return { messages, sending, send, stop, reset };
}

function rid(): string {
  return Math.random().toString(36).slice(2) + Date.now().toString(36);
}
