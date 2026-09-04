#!/bin/sh
set -e

echo Running database migrations...
alembic upgrade head

echo Seeding stocks from Excel...
python manage.py seed /app/data

echo Starting server...
exec python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
