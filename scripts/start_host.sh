#!/bin/sh
set -eu

python -c 'import sys; sys.exit(sys.version_info[:3] != (3, 14, 10))'
python manage.py check_host_config
python manage.py migrate --noinput
python manage.py bootstrap_host
exec gunicorn muiv.wsgi:application --bind "0.0.0.0:${PORT:-8000}" --workers 1 --threads 4 --timeout 40
