#!/bin/sh
# Same checks as the hosted CI test job, run inside the test image.
set -eu
python -c 'import os, platform, sys; print("platform:", platform.machine(), sys.version.split()[0], "pagesize:", os.sysconf("SC_PAGE_SIZE"))'
python -m pytest -q -p no:cacheprovider
umask 077
data_dir="$(mktemp -d)"
export FINANCE_TRACKER_PROTOTYPE_DATABASE_PATH="$data_dir/prototype.sqlite3"
# Ephemeral synthetic key generated per run; never printed.
FINANCE_TRACKER_DJANGO_SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(64))')"
export FINANCE_TRACKER_DJANGO_SECRET_KEY
export DJANGO_SETTINGS_MODULE=finance_tracker.django_app.settings
python -m django check
python -m django makemigrations --check --dry-run
