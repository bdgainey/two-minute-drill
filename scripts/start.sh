#!/bin/sh
set -eu
flask --app app migrate
exec gunicorn 'app:create_app()' \
  --bind "0.0.0.0:${PORT:-8080}" \
  --workers "${WEB_CONCURRENCY:-1}" \
  --threads "${WEB_THREADS:-4}" \
  --preload --timeout 30 --graceful-timeout 25 \
  --access-logfile - --access-logformat 'method=%(m)s status=%(s)s elapsed_us=%(D)s'
