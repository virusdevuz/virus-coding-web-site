from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
import subprocess
import tempfile
import time
import uuid
import zipfile
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.core.cache import cache
from django.utils import timezone

from .models import BackupRun

logger = logging.getLogger("apps.backups")

LOCK_KEY = "backup:running"


class BackupError(RuntimeError):
    pass


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _git_commit() -> str:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=str(settings.BASE_DIR),
            text=True,
            timeout=5,
            stderr=subprocess.DEVNULL,
        ).strip()
    except Exception:  # noqa: BLE001
        return ""


def _database_urls() -> list[tuple[str, str]]:
    urls = []
    for label, key in (("main", "TIDB_DATABASE_URL"), ("auth", "NEON_DATABASE_URL")):
        value = os.getenv(key, "").strip()
        if value:
            urls.append((label, value))
    return urls


def _pg_dump_available() -> bool:
    return shutil.which(getattr(settings, "PG_DUMP_BIN", "pg_dump")) is not None


def _safe_config_files() -> list[Path]:
    allowed = [
        "requirements.txt",
        "Dockerfile",
        ".env.example",
        "docker-compose.yml",
        "docker-compose.production.yml",
        "docker-compose.image.yml",
        "docker-compose.storage.yml",
        "docker-compose.vps.yml",
    ]
    root = Path(settings.BASE_DIR)
    return [root / name for name in allowed if (root / name).is_file()]


def _plan() -> dict:
    media = Path(settings.MEDIA_ROOT)
    private_media = Path(settings.PRIVATE_MEDIA_ROOT)
    root = Path(settings.BACKUP_ROOT)
    probe = root if root.exists() else root.parent
    while not probe.exists() and probe.parent != probe:
        probe = probe.parent
    return {
        "databases": [label for label, _url in _database_urls()],
        "media": media.exists(),
        "private_media": private_media.exists(),
        "configs": [path.name for path in _safe_config_files()],
        "pg_dump": _pg_dump_available(),
        "disk_free_bytes": shutil.disk_usage(str(probe)).free,
        "encryption": bool(settings.BACKUP_ENCRYPTION_KEY),
    }


def _copy_dir(source: Path, destination: Path) -> None:
    if not source.exists():
        return
    shutil.copytree(source, destination, dirs_exist_ok=True)


def _dump_databases(target: Path, include_databases: bool) -> list[dict]:
    results = []
    if not include_databases:
        return results
    pg_dump = getattr(settings, "PG_DUMP_BIN", "pg_dump")
    if not shutil.which(pg_dump):
        raise BackupError("pg_dump topilmadi.")
    for label, url in _database_urls():
        output = target / f"{label}.dump"
        completed = subprocess.run(
            [pg_dump, "--format=custom", "--no-owner", "--file", str(output), url],
            capture_output=True,
            text=True,
            timeout=3600,
            check=False,
            env={**os.environ, "PGCONNECT_TIMEOUT": "20"},
        )
        if completed.returncode != 0:
            raise BackupError(f"{label} database dump failed.")
        if not output.exists() or output.stat().st_size == 0:
            raise BackupError(f"{label} database dump is empty.")
        results.append(
            {
                "name": output.name,
                "size": output.stat().st_size,
                "sha256": _sha256(output),
            }
        )
    return results


def _encrypt_archive(archive: Path, key: str) -> Path:
    try:
        from cryptography.fernet import Fernet

        key_bytes = key.encode("utf-8")
        fernet = Fernet(key_bytes)
        encrypted = archive.with_suffix(archive.suffix + ".enc")
        encrypted.write_bytes(fernet.encrypt(archive.read_bytes()))
        archive.unlink()
        return encrypted
    except Exception as exc:  # noqa: BLE001
        raise BackupError("Backup encryption failed; BACKUP_ENCRYPTION_KEY tekshirilsin.") from exc


def prune_backups() -> dict:
    limits = {
        BackupRun.Kind.DAILY: settings.BACKUP_DAILY_RETENTION,
        BackupRun.Kind.WEEKLY: settings.BACKUP_WEEKLY_RETENTION,
        BackupRun.Kind.MONTHLY: settings.BACKUP_MONTHLY_RETENTION,
        BackupRun.Kind.MANUAL: 10,
    }
    root = Path(settings.BACKUP_ROOT).resolve()
    removed = 0
    for kind, limit in limits.items():
        rows = list(
            BackupRun.objects.filter(kind=kind, status=BackupRun.Status.SUCCESS)
            .order_by("-started_at")[limit:]
        )
        for row in rows:
            if row.archive_path:
                path = Path(row.archive_path).resolve()
                if root in path.parents:
                    path.unlink(missing_ok=True)
            row.delete()
            removed += 1
    return {"removed": removed}


def run_backup(
    kind: str = BackupRun.Kind.MANUAL,
    *,
    execute: bool = False,
    include_databases: bool = True,
    triggered_by_uuid=None,
) -> dict:
    """Create a private backup archive; dry-run is the default safe mode."""
    if kind not in BackupRun.Kind.values:
        raise BackupError("Invalid backup kind.")
    root = Path(settings.BACKUP_ROOT)
    if root.resolve().is_relative_to(Path(settings.MEDIA_ROOT).resolve()) or root.resolve().is_relative_to(
        Path(settings.STATIC_ROOT).resolve()
    ):
        raise BackupError("Backup root must not be inside public media or static files.")
    plan = _plan()
    if plan["disk_free_bytes"] < settings.BACKUP_MIN_FREE_BYTES:
        raise BackupError("Not enough free disk space for a backup.")
    if not execute:
        return {"dry_run": True, "kind": kind, "plan": plan}

    lock_token = uuid.uuid4().hex
    if not cache.add(LOCK_KEY, lock_token, timeout=6 * 3600):
        raise BackupError("Another backup is already running.")
    started = time.monotonic()
    run = BackupRun.objects.create(
        kind=kind,
        status=BackupRun.Status.RUNNING,
        triggered_by_uuid=triggered_by_uuid,
    )
    root.mkdir(parents=True, exist_ok=True)
    temp_dir: Path | None = None
    archive_path: Path | None = None
    try:
        temp_dir = Path(tempfile.mkdtemp(prefix="virus-backup-", dir=str(root)))
        files = _dump_databases(temp_dir, include_databases)
        _copy_dir(Path(settings.MEDIA_ROOT), temp_dir / "media")
        _copy_dir(Path(settings.PRIVATE_MEDIA_ROOT), temp_dir / "private_media")
        config_dir = temp_dir / "config"
        config_dir.mkdir(exist_ok=True)
        for source in _safe_config_files():
            shutil.copy2(source, config_dir / source.name)
        manifest = {
            "created_at": timezone.now().isoformat(),
            "kind": kind,
            "app_version": settings.ASSET_VERSION,
            "git_commit": _git_commit(),
            "databases": files,
            "encrypted": bool(settings.BACKUP_ENCRYPTION_KEY),
            "files": [],
        }
        for path in sorted(temp_dir.rglob("*")):
            if path.is_file() and path.name != "manifest.json":
                manifest["files"].append(
                    {
                        "path": str(path.relative_to(temp_dir)),
                        "size": path.stat().st_size,
                        "sha256": _sha256(path),
                    }
                )
        (temp_dir / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        stamp = timezone.now().strftime("%Y%m%d-%H%M%S")
        archive_base = root / f"virus-{kind}-{stamp}"
        archive_path = Path(shutil.make_archive(str(archive_base), "zip", root_dir=temp_dir))
        if settings.BACKUP_ENCRYPTION_KEY:
            archive_path = _encrypt_archive(archive_path, settings.BACKUP_ENCRYPTION_KEY)
        size = archive_path.stat().st_size
        checksum = _sha256(archive_path)
        run.status = BackupRun.Status.SUCCESS
        run.archive_path = str(archive_path)
        run.total_size = size
        run.checksum = checksum
        run.manifest = manifest
        run.finished_at = timezone.now()
        run.duration_seconds = max(0, int(time.monotonic() - started))
        run.save(
            update_fields=[
                "status",
                "archive_path",
                "total_size",
                "checksum",
                "manifest",
                "finished_at",
                "duration_seconds",
            ]
        )
        prune_backups()
        return {
            "run_id": str(run.pk),
            "archive": archive_path.name,
            "size": size,
            "checksum": checksum,
            "duration_seconds": run.duration_seconds,
        }
    except Exception as exc:
        run.status = BackupRun.Status.FAILED
        run.error = str(exc)[:2000]
        run.finished_at = timezone.now()
        run.duration_seconds = max(0, int(time.monotonic() - started))
        run.save(
            update_fields=["status", "error", "finished_at", "duration_seconds"]
        )
        if archive_path and archive_path.exists():
            archive_path.unlink(missing_ok=True)
        raise
    finally:
        if temp_dir:
            shutil.rmtree(temp_dir, ignore_errors=True)
        cache.delete(LOCK_KEY)
