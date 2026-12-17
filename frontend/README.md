# Supertech Sales Intelligence – Frontend

React 18 + TypeScript (strict) + Vite + Tailwind CSS 3 + Recharts + React Router + TanStack Query.
No environment variables are required. The dev server proxies `/api` to `http://localhost:8000`
(see `vite.config.ts`), so the FastAPI backend must be running there.

```bash
npm install        # once
npm run dev        # http://localhost:5173
npm run build      # type-check (tsc) + production build into dist/
npm run preview    # serve the production build locally
```

The API contract this UI is written against is `../docs/API_CONTRACT.md`.
All figures come from the API; there is no mock or hard-coded data in `src/`.
