"""Two-database router: Neon holds identity, TiDB holds application data.

Cross-database foreign keys are intentionally forbidden. Application models
reference users by UUID only.
"""
from __future__ import annotations


AUTH_APP_LABELS = {
    "accounts",
    "auth",
    "contenttypes",
    "sessions",
    "admin",
    "sites",
    "account",
    "socialaccount",
}
MAIN_APP_LABELS = {
    "core",
    "courses",
    "lessons",
    "quizzes",
    "coding",
    "games",
    "gamification",
    "leaderboard",
    "community",
    "chat",
    "notifications",
    "certificates",
    "dashboard",
    "control_panel",
    "translations",
    "monitoring",
    "backups",
    "classrooms",
    "analytics",
}


class VirusDatabaseRouter:
    """Route auth/identity models to ``auth`` and everything else to ``default``."""

    @staticmethod
    def _db_for(app_label: str) -> str | None:
        if app_label in AUTH_APP_LABELS:
            return "auth"
        if app_label in MAIN_APP_LABELS:
            return "default"
        return None

    def db_for_read(self, model, **hints):
        return self._db_for(model._meta.app_label)

    def db_for_write(self, model, **hints):
        return self._db_for(model._meta.app_label)

    def allow_relation(self, obj1, obj2, **hints):
        db1 = getattr(obj1._state, "db", None)
        db2 = getattr(obj2._state, "db", None)
        if db1 and db2:
            return db1 == db2
        if obj1._meta.app_label in AUTH_APP_LABELS or obj2._meta.app_label in AUTH_APP_LABELS:
            return obj1._meta.app_label in AUTH_APP_LABELS and obj2._meta.app_label in AUTH_APP_LABELS
        return None

    def allow_migrate(self, db, app_label, model_name=None, **hints):
        if app_label in AUTH_APP_LABELS:
            return db == "auth"
        if app_label in MAIN_APP_LABELS:
            return db == "default"
        # Block unknown apps from accidentally creating tables in either database.
        return False
