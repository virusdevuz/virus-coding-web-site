"""Verify real PostgreSQL wire compatibility for both mandatory databases."""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django  # noqa: E402

django.setup()

from django.db import connections  # noqa: E402


def main() -> int:
    ok = True
    for alias in ("default", "auth"):
        started = time.perf_counter()
        try:
            connection = connections[alias]
            with connection.cursor() as cursor:
                cursor.execute("SELECT current_database(), version()")
                database, version = cursor.fetchone()
            elapsed = int((time.perf_counter() - started) * 1000)
            print(f"[OK] {alias}: database={database} latency={elapsed}ms driver=PostgreSQL wire")
            print(f"     {version[:100]}")
        except Exception as exc:  # noqa: BLE001
            ok = False
            print(f"[FAIL] {alias}: {type(exc).__name__} — credentials/host/SSL or PostgreSQL compatibility problem")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
