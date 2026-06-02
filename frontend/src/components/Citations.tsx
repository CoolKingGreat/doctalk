import { useState } from 'react';
import type { Citation } from '../types';

interface Props {
  citations: Citation[];
}

export function Citations({ citations }: Props) {
  const [open, setOpen] = useState(false);
  if (citations.length === 0) return null;

  return (
    <div className="citations">
      <button
        type="button"
        className="citations-toggle"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
      >
        {open ? 'Hide' : 'Show'} {citations.length} source{citations.length === 1 ? '' : 's'}
      </button>
      {open && (
        <ol className="citations-list">
          {citations.map((c) => (
            <li key={c.index} className="citation">
              <div className="citation-head">
                <span className="citation-tag">#{c.index}</span>
                <span className="citation-source">{c.source}</span>
                {c.page != null && <span className="citation-page">p. {c.page}</span>}
              </div>
              <p className="citation-preview">{c.preview}</p>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}
