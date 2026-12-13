# Deploy the backend on Render (free tier)

`render.yaml` (repo root) defines the web service (`rootDir: backend`, gunicorn, health check `/api/health/`, production security env).

## Steps in the Render dashboard
1. Push this repo to GitHub (done: `Priyadarshini0908/Ferovia`).
2. Render dashboard -> **New +** -> **Blueprint** -> connect the GitHub repo -> pick branch `main` -> Render reads `render.yaml`.
3. When prompted for the `sync: false` variables, enter them (they are never stored in git):

| Variable | Value |
|---|---|
| `SEED_ADMIN_PASSWORD` | a strong password you choose (admin@ferovia.local) |
| `SEED_OPERATOR_PASSWORD` | strong password (operator@ferovia.local and engineer@ferovia.local) |
| `SEED_VIEWER_PASSWORD` | strong password (qc@ferovia.local; the variable keeps its old name) |
| `ANTHROPIC_API_KEY` | optional; leave empty to use the deterministic fallback (`"source":"fallback"`) |
| `ANTHROPIC_MODEL` | optional model id when a key is set |

   Already set by the blueprint: `DJANGO_DEBUG=False`, `DJANGO_SECRET_KEY` (auto-generated), `DJANGO_ALLOWED_HOSTS=.onrender.com`, `SECURE_SSL_REDIRECT=True`, `SESSION_COOKIE_SECURE=True`, `CSRF_COOKIE_SECURE=True`, `SECURE_HSTS_SECONDS=31536000`.
4. Click **Apply**. First build installs requirements, runs `collectstatic`, `migrate`, `seed_demo`.
5. Open `https://<service>.onrender.com/api/health/` -> `{"status":"ok","service":"ferovia-backend"}`.
6. (Optional, for CI) Render service -> Settings -> **Deploy Hook** -> copy the URL into the GitHub secret `RENDER_DEPLOY_HOOK`; set repo variable `TARGET_URL=https://<service>.onrender.com` for read-only smoke checks.

## CORS for the web app (required for https://priyadarshini0908.github.io/Ferovia/)
Browsers block API calls from the GitHub Pages site unless the backend allows its origin. In the Render dashboard -> your service -> **Environment** -> add:

| Key | Value |
|---|---|
| `CORS_ALLOWED_ORIGINS` | `https://priyadarshini0908.github.io` |

Origin only: no `/Ferovia` path, no trailing slash. Several origins are comma-separated (e.g. add `,http://localhost:5500` for local testing). Save -> Render redeploys (~1-2 min). Verify:
`curl -i -X OPTIONS https://<service>.onrender.com/api/auth/login/ -H "Origin: https://priyadarshini0908.github.io" -H "Access-Control-Request-Method: POST"` must show `access-control-allow-origin: https://priyadarshini0908.github.io`.
The Android app is unaffected (native apps don't use CORS).

## Persistent database (Render Postgres) - stops batches disappearing
The default SQLite file lives on Render's ephemeral disk and is lost on every restart, sleep or redeploy (every push to `main` redeploys). Use Postgres:

**If your web service was created by hand (service `ferovia-backend-...`):**
1. Render dashboard -> **New +** -> **PostgreSQL**. Name `ferovia-db`, database `ferovia`, **Region = the same region as the web service**, Instance type **Free** -> **Create Database**.
2. Wait until it shows *Available*, then open it -> **Connections** -> copy **Internal Database URL** (starts with `postgres://`, host `dpg-...-a`; internal = faster, no SSL setup).
3. Web service -> **Environment** -> **Add Environment Variable**: `DATABASE_URL` = the internal URL -> **Save changes**. Render redeploys.
4. The build runs `migrate` (creates the tables in Postgres) and `seed_demo` (creates demo users, 8 sample batches, 14 golden reference batches (2 per organism) and their synthetic time-series readings (see docs/SCIENCE.md); idempotent - user-created batches are never touched, and seeded batches are re-synced to their seed values on each deploy).
5. Check: log in on the web app / phone, create a batch, then Render -> **Manual Deploy** -> *Deploy latest commit* and confirm the batch is still there.

**If you use the blueprint (`render.yaml`):** it already declares `ferovia-db` and wires `DATABASE_URL` via `fromDatabase`; just **Apply** the blueprint.

Notes:
- The old SQLite data is not migrated (it was demo/test data); you start from the seeded demo state.
- Everybody must log in again (new database = new user rows/tokens).
- Free Postgres on Render is time-limited (currently 30 days, then it must be upgraded or it is deleted) and small; check the dashboard banner for the exact expiry date and re-create/export before your demo date if needed.
- The app code is unchanged: Django reads `DATABASE_URL` (`psycopg` driver added in `backend/requirements.txt`, connection reuse via `DB_CONN_MAX_AGE`, default 60 s).
- Not verified here: no local Postgres was available; tests (94) ran on SQLite and the URL parsing/driver import was checked. The first Render deploy with `DATABASE_URL` is the real test.
- Uploaded photos are still stored on the ephemeral disk (not in Postgres).

## Optional: second web link as a Render Static Site (short URL)
The web client is plain static files, so it can also be hosted on Render for a shorter link:
1. Render dashboard > **New +** > **Static Site** > pick the Ferovia repo.
2. Name it e.g. `ferovia-app` (gives `https://ferovia-app.onrender.com`; the name must be free).
3. Branch `main`, **Root Directory** `web`, **Build Command** empty (or `echo none`), **Publish Directory** `.` (relative to the root dir, i.e. `web`).
4. Add a rewrite rule only if you want path links: none needed, the app uses `#/` hash routes.
5. Backend service > Environment > edit `CORS_ALLOWED_ORIGINS` to a comma-separated list (origins only, no path, no trailing slash):
   `https://priyadarshini0908.github.io,https://ferovia-app.onrender.com`
   then save (Render restarts the backend).
Keep `web/config.js` pointing at the backend URL; both hosted copies then share one database.

## Free-tier caveats (be upfront in the viva)
- The instance sleeps after ~15 min idle; the first request takes ~30-60 s.
- Without `DATABASE_URL`, SQLite lives on the ephemeral disk: **data resets on every redeploy/restart**. Use the Postgres section above.
- Uploaded photos are also ephemeral.
- Never run destructive tests or heavy load against it; E2E/DAST/load run on the CI-local backend.
