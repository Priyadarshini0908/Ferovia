# Repository configuration (GitHub)

| Setting | Value |
|---|---|
| Pages source | Settings -> Pages -> Deploy from branch -> `gh-pages` / root (branch is created by the first successful `android-e2e` run on `main`) |
| Workflow permissions | Settings -> Actions -> General -> *Read and write permissions* (the `report` job declares `contents: write`) |
| Branch protection (recommended) | `main`: require PR + status checks `Build debug APK + unit tests`, `Security Review` |
| Environments | none required |

## Secrets (Settings -> Secrets and variables -> Actions)
| Name | Used by | If missing |
|---|---|---|
| `SEED_ADMIN_PASSWORD`, `SEED_OPERATOR_PASSWORD`, `SEED_VIEWER_PASSWORD` | E2E, security, load workflows (`seed_demo`) | random per-run values (E2E) / documented CI-only defaults (security) |
| `DJANGO_SECRET_KEY` | CI backend | random per run |
| `ANTHROPIC_API_KEY` | backend AI endpoint | deterministic fallback (`"source":"fallback"`) |
| `RENDER_DEPLOY_HOOK` | optional deploy trigger | skipped |

## Variables
| Name | Purpose |
|---|---|
| `PAGES_BASE_URL` | report links (default derived: `https://<owner>.github.io/<repo>`) |
| `TARGET_URL` | Render URL for read-only smoke / manual load runs |
| `ANTHROPIC_MODEL` | model id for the AI endpoint |

Live report URL after the first run: `${PAGES_BASE_URL}/reports/latest/execution-report.html`.
