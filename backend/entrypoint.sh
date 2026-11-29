#!/usr/bin/env sh
set -eu

echo "[entrypoint] Waiting for PostgreSQL connectivity..."
python - <<'PY'
import os
import time
from sqlalchemy import create_engine, text

db_url = os.getenv("DATABASE_URL")
for attempt in range(1, 31):
    try:
        engine = create_engine(db_url)
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        print(f"[entrypoint] Database ready on attempt {attempt}.")
        break
    except Exception as exc:
        if attempt == 30:
            raise RuntimeError(f"Database unreachable after 30 attempts: {exc}") from exc
        time.sleep(1)
PY

if [ -f "/app/backend/alembic.ini" ]; then
    echo "[entrypoint] Running alembic upgrade head in /app/backend..."
    (cd /app/backend && alembic upgrade head)
elif [ -f "/app/alembic.ini" ]; then
    echo "[entrypoint] Running alembic upgrade head in /app..."
    (cd /app && alembic upgrade head)
else
    echo "[entrypoint] alembic.ini not found yet; creating ORM metadata tables..."
    python - <<'PY'
from app import create_app
from app.extensions import db

app = create_app()
with app.app_context():
    db.create_all()
PY
fi

if [ -f "/app/backend/scripts/seed.py" ]; then
    echo "[entrypoint] Running backend/scripts/seed.py..."
    (cd /app && python /app/backend/scripts/seed.py)
elif [ -f "/app/scripts/seed.py" ]; then
    echo "[entrypoint] Running scripts/seed.py..."
    (cd /app && python /app/scripts/seed.py)
else
    echo "[entrypoint] No seed.py found yet; skipping seed step."
fi

echo "[entrypoint] Starting application server: $*"
exec "$@"
