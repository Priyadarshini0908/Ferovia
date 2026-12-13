#!/usr/bin/env bash
# Runs every scanner and stores raw output in "Vulnerability Test Results/raw". Never fails on findings (the gate decides).
set -uo pipefail
R="Vulnerability Test Results/raw"; mkdir -p "$R"
python -m bandit -r backend -x backend/staticfiles,backend/media -f json -o "$R/bandit.json" -q || true
python -m pip_audit -r backend/requirements.txt -f json -o "$R/pip-audit.json" > "$R/pip-audit.stderr.txt" 2>&1 || true
semgrep --config p/python --config p/django --json --output "$R/semgrep.json" --quiet backend --exclude staticfiles || true
trivy fs --scanners vuln,secret,misconfig --format json --output "$R/trivy.json" --skip-dirs app/app/build . > "$R/trivy.stderr.txt" 2>&1 || true
gitleaks detect --source . --config .gitleaks.toml --report-format json --report-path "$R/gitleaks.json" --no-banner > "$R/gitleaks.stdout.txt" 2>&1 || true
# the catalogue reads check-deploy.txt: regenerate it from this code (production defaults), never use a committed copy
rm -f "$R/check-deploy.txt"
( cd backend && DJANGO_SECRET_KEY="$(python -c 'import secrets;print(secrets.token_urlsafe(60))')" DJANGO_DEBUG=False \
  python manage.py check --deploy 2>&1 | grep -E "security\.|identified" | cut -c1-120 > "../$R/check-deploy.txt" ) || true
( cd backend && DJANGO_SECRET_KEY="$(python -c 'import secrets;print(secrets.token_urlsafe(60))')" DJANGO_DEBUG=False \
  SECURE_SSL_REDIRECT=True SESSION_COOKIE_SECURE=True CSRF_COOKIE_SECURE=True SECURE_HSTS_SECONDS=3600 \
  python manage.py check --deploy 2>&1 | grep -E "security\.|identified" | cut -c1-120 > "../$R/check-deploy.after.txt" ) || true
( cd backend && DJANGO_SECRET_KEY=x python ../scripts/security/endpoint_inventory.py "../$R/endpoints.json" ) || true
