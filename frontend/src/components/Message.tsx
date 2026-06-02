import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import type { Message as Msg } from '../types';
import { Citations } from './Citations';

interface Props {
  message: Msg;
  streaming?: boolean;
}

export function Message({ message, streaming }: Props) {
  const isUser = message.role === 'user';
  const showCursor = streaming && message.content.length === 0;

  return (
    <article className={`message ${isUser ? 'is-user' : 'is-ai'} ${message.error ? 'is-error' : ''}`}>
      <div className="message-bubble">
        {isUser ? (
          <p>{message.content}</p>
        ) : showCursor ? (
          <p className="thinking">
            Thinking<span className="dots" aria-hidden="true">…</span>
          </p>
        ) : (
          <ReactMarkdown remarkPlugins={[remarkGfm]}>
            {message.content || ' '}
          </ReactMarkdown>
        )}
        {streaming && message.content.length > 0 && (
          <span className="caret" aria-hidden="true" />
        )}
      </div>
      {!isUser && message.citations && message.citations.length > 0 && (
        <Citations citations={message.citations} />
      )}
    </article>
  );
}
