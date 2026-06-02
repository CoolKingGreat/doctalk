import { useCallback, useRef, useState, type DragEvent } from 'react';
import { uploadPdf } from '../api';

interface Props {
  onUploaded: (filename: string) => void;
  onError: (message: string) => void;
}

export function FileUploader({ onUploaded, onError }: Props) {
  const [busy, setBusy] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [filename, setFilename] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const handleFile = useCallback(
    async (file: File) => {
      if (!file.name.toLowerCase().endsWith('.pdf')) {
        onError('Only PDF files are supported.');
        return;
      }
      setBusy(true);
      setFilename(file.name);
      try {
        const res = await uploadPdf(file);
        onUploaded(res.filename);
      } catch (err) {
        onError((err as Error).message);
      } finally {
        setBusy(false);
      }
    },
    [onUploaded, onError],
  );

  const onDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setDragging(false);
    const file = e.dataTransfer.files?.[0];
    if (file) handleFile(file);
  };

  return (
    <div
      className={`uploader ${dragging ? 'is-dragging' : ''} ${busy ? 'is-busy' : ''}`}
      onDragOver={(e) => {
        e.preventDefault();
        setDragging(true);
      }}
      onDragLeave={() => setDragging(false)}
      onDrop={onDrop}
      role="region"
      aria-label="PDF upload"
    >
      <input
        ref={inputRef}
        type="file"
        accept="application/pdf"
        className="visually-hidden"
        onChange={(e) => {
          const f = e.target.files?.[0];
          if (f) handleFile(f);
          e.target.value = '';
        }}
        aria-label="Choose a PDF file"
      />
      <div className="uploader-body">
        <div className="uploader-icon" aria-hidden="true">
          {busy ? '⏳' : '📄'}
        </div>
        <div className="uploader-text">
          <strong>{busy ? 'Indexing…' : 'Add a PDF'}</strong>
          <span>
            {busy
              ? filename
              : 'Drop a file here or '}
            {!busy && (
              <button
                type="button"
                className="link-button"
                onClick={() => inputRef.current?.click()}
              >
                browse
              </button>
            )}
          </span>
        </div>
      </div>
    </div>
  );
}
