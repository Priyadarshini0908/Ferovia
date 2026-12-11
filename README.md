# Ferovia web client

Static single-page app (vanilla JS, no build). Same Render API and navy theme as the Android app; `data-testid` values mirror the Android test tags (`docs/TEST_IDS.md`).

- Live: https://priyadarshini0908.github.io/Ferovia/ (published by `.github/workflows/web-pages.yml` to the gh-pages root; test reports stay under `/reports/`).
- API URL: `config.js`. Override for one browser with `?api=https://host/` (stored in localStorage).
- Local preview: `cd web; python -m http.server 5500` -> http://localhost:5500 (add `http://localhost:5500` to `CORS_ALLOWED_ORIGINS`, see `docs/RENDER_DEPLOY.md`).
- Font: Poppins (OFL, `fonts/OFL.txt`). Tokens are kept in `localStorage` (a trade-off of static hosting; all DOM is built with `textContent`, no `innerHTML`).
