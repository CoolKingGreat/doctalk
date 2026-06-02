import { useCallback, useEffect, useState } from 'react';
import { deleteDocument, fetchStatus } from './api';
import { DocumentList } from './components/DocumentList';
import { FileUploader } from './components/FileUploader';
import { MessageInput } from './components/MessageInput';
import { MessageList } from './components/MessageList';
import { useChat } from './hooks/useChat';
import './App.css';

function App() {
  const [documents, setDocuments] = useState<string[]>([]);
  const [selectedDoc, setSelectedDoc] = useState<string | null>(null);
  const [reranker, setReranker] = useState(false);
  const [toast, setToast] = useState<string | null>(null);

  const { messages, sending, send, stop, reset } = useChat();

  const refreshStatus = useCallback(async () => {
    try {
      const status = await fetchStatus();
      setDocuments(status.documents);
      setReranker(status.reranker);
    } catch (err) {
      setToast(`Could not reach backend: ${(err as Error).message}`);
    }
  }, []);

  useEffect(() => {
    refreshStatus();
  }, [refreshStatus]);

  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => setToast(null), 4500);
    return () => clearTimeout(t);
  }, [toast]);

  const handleUploaded = (filename: string) => {
    setToast(`Indexed ${filename}.`);
    refreshStatus();
  };

  const handleDelete = async (name: string) => {
    try {
      const status = await deleteDocument(name);
      setDocuments(status.documents);
      if (selectedDoc === name) setSelectedDoc(null);
      setToast(`Removed ${name}.`);
    } catch (err) {
      setToast((err as Error).message);
    }
  };

  const canChat = documents.length > 0;

  return (
    <div className="layout">
      <aside className="sidebar">
        <header className="brand">
          <h1>doctalk</h1>
          <p>Chat with your PDFs, locally</p>
        </header>

        <FileUploader onUploaded={handleUploaded} onError={(m) => setToast(m)} />

        <section className="docs">
          <div className="docs-head">
            <h2>Documents</h2>
            {reranker && <span className="badge">reranker</span>}
          </div>
          <DocumentList
            documents={documents}
            selected={selectedDoc}
            onSelect={setSelectedDoc}
            onDelete={handleDelete}
          />
        </section>

        <footer className="sidebar-foot">
          <button type="button" className="ghost-btn" onClick={reset} disabled={messages.length === 0}>
            Clear conversation
          </button>
        </footer>
      </aside>

      <main className="chat">
        <MessageList messages={messages} sending={sending} />
        <MessageInput
          disabled={!canChat}
          sending={sending}
          onSend={(text) => send(text, selectedDoc)}
          onStop={stop}
        />
      </main>

      {toast && (
        <div className="toast" role="status" aria-live="polite">
          {toast}
        </div>
      )}
    </div>
  );
}

export default App;
