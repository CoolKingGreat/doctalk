import { useEffect, useRef } from 'react';
import type { Message as Msg } from '../types';
import { Message } from './Message';

interface Props {
  messages: Msg[];
  sending: boolean;
}

export function MessageList({ messages, sending }: Props) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.scrollTo({ top: el.scrollHeight, behavior: 'smooth' });
  }, [messages, sending]);

  if (messages.length === 0) {
    return (
      <div className="messages empty" ref={ref}>
        <div className="empty-state">
          <h2>Talk to your documents</h2>
          <p>Upload one or more PDFs, then ask a question. Answers include citations to the source pages.</p>
          <ul>
            <li>"Summarize chapter 3 in five bullets."</li>
            <li>"What does the document say about X?"</li>
            <li>"Compare the two approaches mentioned."</li>
          </ul>
        </div>
      </div>
    );
  }

  return (
    <div className="messages" ref={ref}>
      {messages.map((m, i) => {
        const isLast = i === messages.length - 1;
        const streaming = sending && isLast && m.role === 'assistant';
        return <Message key={m.id} message={m} streaming={streaming} />;
      })}
    </div>
  );
}
