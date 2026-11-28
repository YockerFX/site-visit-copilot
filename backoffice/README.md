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

## Planner view: exceptions first

The visit page opens on "Zu prüfen": regulatory flags (TRGS 519, VDE 4100 ...), then conflicts, missing required items and needs-human items. Every row shows value, status chip (icon + word), confidence band (sicher / prüfen / unsicher, number on hover) and inline evidence (bbox crop or quote with mm:ss, "Kein Beleg" otherwise). Filled items sit in a collapsed list per checklist block, the audit log (`GET /audit-events`) is the "Verlauf" next to it.

- Conflicts: photo and quote side by side; "Anderer Wert" needs a reason. The reason is sent as `note` on the item PATCH and shows in the Verlauf.
- "Bei Uwe anfordern" on missing photo items calls `POST /api/visits/{id}/requests`; the row shows "Angefordert" until the photo arrives.
- "Besuch freigeben" stays disabled until every regulatory flag is acknowledged (`PATCH /flags/{id}` with `status: acknowledged`).
- Keys: `j`/`k` next/previous item, `Enter` opens the evidence, `Esc` closes it.
