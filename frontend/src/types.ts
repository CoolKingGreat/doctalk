export type MessageRole = 'user' | 'assistant';

export interface Citation {
  index: number;
  source: string;
  page: number | null;
  preview: string;
}

export interface Message {
  id: string;
  role: MessageRole;
  content: string;
  citations?: Citation[];
  error?: boolean;
}

export interface StatusResponse {
  documents: string[];
  current_doc: string | null;
  reranker: boolean;
}

export interface UploadResponse {
  status: string;
  filename: string;
  chunks: number;
}
