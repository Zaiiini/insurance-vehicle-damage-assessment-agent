# Frontend (React + Vite)

```bash
npm install
npm run dev        # http://localhost:5173  (port is fixed: the backend's CORS allows it)
npm run build      # production build in dist/
```
Backend address defaults to `http://localhost:8000`. To change it: `cp .env.example .env` and edit `VITE_API_URL`.

Screens: `/` upload · `/claims` list · `/claims/:id` progress, "more photos needed", review and approve.
Structure: `src/api/client.js` (all backend calls) · `src/hooks/useClaim.js` (polling) · `src/pages` · `src/components`.
