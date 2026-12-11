# Deploy the backend on Render (free tier)

`render.yaml` (repo root) defines the web service (`rootDir: backend`, gunicorn, health check `/api/health/`, production security env).

## Steps in the Render dashboard
1. Push this repo to GitHub (done: `Priyadarshini0908/Ferovia`).
2. Render dashboard -> **New +** -> **Blueprint** -> connect the GitHub repo -> pick branch `main` -> Render reads `render.yaml`.
3. When prompted for the `sync: false` variables, enter them (they are never stored in git):

| Variable | Value |
|---|---|
| `SEED_ADMIN_PASSWORD` | a strong password you choose (admin@ferovia.local) |
| `SEED_OPERATOR_PASSWORD` | strong password (operator@ferovia.local) |
| `SEED_VIEWER_PASSWORD` | strong password (viewer@ferovia.local) |
| `ANTHROPIC_API_KEY` | optional; leave empty to use the deterministic fallback (`"source":"fallback"`) |
| `ANTHROPIC_MODEL` | optional model id when a key is set |

   Already set by the blueprint: `DJANGO_DEBUG=False`, `DJANGO_SECRET_KEY` (auto-generated), `DJANGO_ALLOWED_HOSTS=.onrender.com`, `SECURE_SSL_REDIRECT=True`, `SESSION_COOKIE_SECURE=True`, `CSRF_COOKIE_SECURE=True`, `SECURE_HSTS_SECONDS=31536000`.
4. Click **Apply**. First build installs requirements, runs `collectstatic`, `migrate`, `seed_demo`.
5. Open `https://<service>.onrender.com/api/health/` -> `{"status":"ok","service":"ferovia-backend"}`.
6. (Optional, for CI) Render service -> Settings -> **Deploy Hook** -> copy the URL into the GitHub secret `RENDER_DEPLOY_HOOK`; set repo variable `TARGET_URL=https://<service>.onrender.com` for read-only smoke checks.

## Free-tier caveats (be upfront in the viva)
- The instance sleeps after ~15 min idle; the first request takes ~30-60 s.
- SQLite lives on the ephemeral disk: **data resets on every redeploy/restart** (seed_demo re-creates users and sample batches). For persistence use a Render Postgres + `DATABASE_URL`.
- Uploaded photos are also ephemeral.
- Never run destructive tests or heavy load against it; E2E/DAST/load run on the CI-local backend.
