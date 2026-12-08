import atexit

from django.apps import AppConfig


def _close_database_pools() -> None:
    """Close pooled connections cleanly during interpreter shutdown.

    Standalone management commands never pass through a request cycle, so
    Django's normal request-finished cleanup does not run. Without this hook,
    psycopg's pool workers can emit an interpreter-shutdown warning even though
    the database work completed successfully.
    """
    from django.db import connections

    for connection in connections.all(initialized_only=True):
        try:
            close_pool = getattr(connection, "close_pool", None)
            if close_pool and getattr(connection, "pool", None):
                close_pool()
            else:
                connection.close()
        except Exception:  # noqa: BLE001
            pass


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.core"
    verbose_name = "Core"

    def ready(self) -> None:
        atexit.register(_close_database_pools)
