# Backoffice

Planner view for site visits (React + Vite + TypeScript + Tailwind).

## Run against a local backend

1. Backend: `API_TOKEN=<secret> ALLOWED_ORIGINS=http://localhost:5173 uv run uvicorn app.main:app --port 8000` (repo root).
2. Frontend: `VITE_API_URL=http://localhost:8000 npm run dev`.
3. Open the page and enter the token in the dialog. It is kept in `sessionStorage` only, never in the bundle.

Without `VITE_API_URL` the app shows the bundled demo visits with a "Demo data" badge.

The open visit is polled every 3 s (paused while the tab is hidden). A 401 reopens the token dialog.

## Checks

`npm run lint && npm run build`, and `npm run check:adapter [saved-checklist-y.json]` for the backend-to-UI mapping.
