# Frontend

React 19, React Router 7, Tailwind CSS 3 und shadcn/ui, gebaut mit **Vite**
(seit 2026-09-25, vorher Create React App, AUDIT.md #58).

```bash
yarn install
yarn start      # Dev-Server auf Port 3000
yarn build      # Produktionsbuild nach build/
yarn preview    # den Build lokal ausliefern
```

- Die Backend-Adresse kommt beim Bauen aus `REACT_APP_BACKEND_URL`; leer
  heisst relatives `/api` (Server-Stack hinter Caddy).
- Konfiguration und die Gruende fuer jede Abweichung vom Vite-Standard:
  `vite.config.mjs`.
- Paketmanager ist **yarn** 1 (`yarn.lock`); ein `package-lock.json` gibt es
  nicht mehr.
- Mehr zur Anwendung: `CLAUDE.md` im Repo-Wurzelverzeichnis.
