#!/usr/bin/env bash
# Render build step: install packages, collect static files, update the database.
set -o errexit

pip install -r requirements.txt
python manage.py collectstatic --no-input
python manage.py migrate --no-input

# Optional: create the first admin account from environment variables (set them in the Render dashboard).
# Needs DJANGO_SUPERUSER_EMAIL, DJANGO_SUPERUSER_DISPLAY_NAME and DJANGO_SUPERUSER_PASSWORD. Safe to repeat.
if [ -n "${DJANGO_SUPERUSER_EMAIL:-}" ] && [ -n "${DJANGO_SUPERUSER_PASSWORD:-}" ]; then
  python manage.py createsuperuser --no-input || echo "Admin account already exists, skipping."
fi
