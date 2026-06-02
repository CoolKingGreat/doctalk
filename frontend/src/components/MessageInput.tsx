import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from 'react';

interface Props {
  disabled: boolean;
  sending: boolean;
  onSend: (text: string) => void;
  onStop: () => void;
}

export function MessageInput({ disabled, sending, onSend, onStop }: Props) {
  const [text, setText] = useState('');
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = `${Math.min(el.scrollHeight, 200)}px`;
  }, [text]);

  const submit = (e?: FormEvent) => {
    e?.preventDefault();
    if (!text.trim() || disabled) return;
    onSend(text);
    setText('');
  };

  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      submit();
    }
  };

  return (
    <form className="composer" onSubmit={submit}>
      <textarea
        ref={textareaRef}
        value={text}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={onKeyDown}
        placeholder={
          disabled && !sending
            ? 'Upload a PDF to start asking questions…'
            : 'Ask a question (Shift+Enter for newline)'
        }
        rows={1}
        disabled={disabled && !sending}
        aria-label="Message"
      />
      {sending ? (
        <button type="button" className="composer-btn stop" onClick={onStop}>
          Stop
        </button>
      ) : (
        <button type="submit" className="composer-btn" disabled={disabled || !text.trim()}>
          Send
        </button>
      )}
    </form>
  );
}
