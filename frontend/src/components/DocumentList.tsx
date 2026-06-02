interface Props {
  documents: string[];
  selected: string | null;
  onSelect: (doc: string | null) => void;
  onDelete: (doc: string) => void;
}

export function DocumentList({ documents, selected, onSelect, onDelete }: Props) {
  if (documents.length === 0) {
    return <div className="doc-empty">No documents indexed yet.</div>;
  }
  return (
    <ul className="doc-list" aria-label="Indexed documents">
      <li>
        <button
          type="button"
          className={`doc-chip ${selected === null ? 'is-selected' : ''}`}
          onClick={() => onSelect(null)}
        >
          All documents
        </button>
      </li>
      {documents.map((name) => (
        <li key={name}>
          <button
            type="button"
            className={`doc-chip ${selected === name ? 'is-selected' : ''}`}
            onClick={() => onSelect(name)}
            title={name}
          >
            {name}
          </button>
          <button
            type="button"
            className="doc-delete"
            aria-label={`Remove ${name}`}
            onClick={() => onDelete(name)}
          >
            ×
          </button>
        </li>
      ))}
    </ul>
  );
}
