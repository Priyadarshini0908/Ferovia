#!/usr/bin/env bash
# Starts the Django backend INSIDE the CI runner (migrate + seed_demo + gunicorn on 0.0.0.0:8000).
# The emulator reaches it at http://10.0.2.2:8000/. Requires SEED_*_PASSWORD, DJANGO_SECRET_KEY in env.
set -euo pipefail
cd "$(dirname "$0")/../../backend"
python -m pip install -q -r requirements.txt
export DJANGO_DEBUG=False
# this server is plain http inside the runner: switch off the production-only https settings
export SECURE_SSL_REDIRECT=False SESSION_COOKIE_SECURE=False CSRF_COOKIE_SECURE=False SECURE_HSTS_SECONDS=0
export DJANGO_ALLOWED_HOSTS="localhost,127.0.0.1,10.0.2.2"
export DATABASE_URL="sqlite:///$PWD/ci-e2e.sqlite3"
# E2E runs hundreds of logins from one IP; relax throttles here only (throttling is verified by the security suite).
export THROTTLE_LOGIN_RATE="5000/minute" THROTTLE_ANON_RATE="50000/minute" THROTTLE_USER_RATE="500000/minute"
python manage.py collectstatic --noinput >/dev/null
python manage.py migrate --noinput
python manage.py seed_demo
mkdir -p ../"Test Results"/Logs
nohup gunicorn ferovia.wsgi:application --bind 0.0.0.0:8000 --workers 3 --timeout 60 \
  --access-logfile "../Test Results/Logs/backend-access.log" --error-logfile "../Test Results/Logs/backend-error.log" \
  > "../Test Results/Logs/backend-stdout.log" 2>&1 &
echo $! > /tmp/backend.pid
for i in $(seq 1 40); do
  if curl -fsS http://127.0.0.1:8000/api/health/ >/dev/null 2>&1; then echo "backend healthy after ${i}s"; exit 0; fi
  sleep 1
done
echo "backend did not become healthy" >&2; tail -50 "../Test Results/Logs/backend-error.log" >&2 || true; exit 1
