# doctalk — frontend

A small React + Vite + TypeScript UI for the local RAG backend.

## What's in here

- **Streaming chat** via SSE — tokens render as they arrive, with a Stop button to abort
- **Multi-document** sidebar with filter chips and delete
- **Citations** under each answer, with page numbers and chunk previews
- **Drag-and-drop** PDF upload with size/type validation handled by the backend
- **Markdown rendering** (`react-markdown` + `remark-gfm`) for code, tables, lists
- **Auto-scroll** on new content; conversation persisted to `localStorage`
- **Keyboard**: Enter sends, Shift+Enter newlines
- **Accessible**: labels, `aria-live` toast, reduced reliance on color

## Run

```bash
npm install
npm run dev
```

The dev server proxies `/api` to `http://localhost:8000` (see `vite.config.ts`),
so start the backend separately:

```bash
cd ../backend
uvicorn main:app --reload
```

## Build

```bash
npm run build
npm run preview
```

The Dockerfile builds the static bundle and serves it with nginx (which also
proxies `/api/` to the backend service on the docker network).
