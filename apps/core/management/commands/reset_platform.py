from __future__ import annotations

import logging
import shutil
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.sessions.models import Session
from django.core.cache import cache
from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.accounts.models import (
    AuthSecurityLog,
    EmailVerification,
    LoginHistory,
    TeacherApplication,
    TwoFactorBackupCode,
    UserProfile,
)
from apps.certificates.models import Certificate, CertificateVerificationLog
from apps.chat.models import (
    BlockedUser,
    ChatMembership,
    ChatRoom,
    Message,
    MessageReaction,
    MessageReadReceipt,
    MessageRequest,
)
from apps.chat.services import ensure_global_rooms
from apps.coding.models import CodeSubmission
from apps.community.models import QuestionAnswer, QuestionPost, Vote
from apps.core.models import AuditLog, ContactMessage, PlatformCounter, Report
from apps.courses.models import CourseSubmission
from apps.games.models import GameResult
from apps.gamification.models import (
    DailyActivity,
    UserAchievement,
    UserXP,
    XPTransaction,
)
from apps.lessons.models import Enrollment, UserProgress
from apps.monitoring.models import ErrorEvent, HealthSnapshot
from apps.notifications.models import Notification
from apps.quizzes.models import QuizAttempt

logger = logging.getLogger("apps.core.reset_platform")
User = get_user_model()


class Command(BaseCommand):
    help = (
        "Reset user-generated data while preserving curriculum. Deletes every user "
        "except --keep, all activity, messages, certificates, reports and logs."
    )

    def add_arguments(self, parser):
        parser.add_argument("--confirm", action="store_true", help="Actually perform the reset.")
        parser.add_argument("--dry-run", action="store_true", help="Show counts without deleting.")
        parser.add_argument("--keep", default="admin", help="Username to preserve (default: admin).")

    def handle(self, *args, **options):
        keeper = (
            User.objects.using("auth")
            .select_related("profile")
            .filter(username=options["keep"])
            .first()
        )
        if keeper is None:
            raise CommandError(f"Keeper user '{options['keep']}' not found.")
        if not keeper.is_superuser:
            raise CommandError("The keeper account must be a superuser.")

        counts = self._counts()
        self.stdout.write(
            "Reset scope: users=%s profiles=%s activity=%s messages=%s certificates=%s"
            % (
                counts["Users"],
                counts["UserProfile"],
                counts["UserXP"] + counts["Enrollment"] + counts["UserProgress"],
                counts["Message"],
                counts["Certificate"],
            )
        )
        if options["dry_run"]:
            self.stdout.write(self.style.WARNING("Dry run: nothing deleted."))
            return
        if not options["confirm"]:
            raise CommandError("Refusing to delete data without --confirm. Use --dry-run first.")

        avatar_paths = list(
            UserProfile.objects.using("auth")
            .exclude(user_id=keeper.pk)
            .exclude(avatar="")
            .values_list("avatar", flat=True)
        )
        certificate_paths = list(
            Certificate.objects.exclude(pdf_file="").values_list("pdf_file", flat=True)
        )

        main_counts = self._reset_main_data()
        auth_counts = self._reset_auth_data(keeper)
        self._cleanup_files(keeper, avatar_paths, certificate_paths)

        try:
            cache.clear()
        except Exception:  # noqa: BLE001
            logger.warning("Cache clear failed after platform reset", exc_info=True)

        self.stdout.write(
            self.style.SUCCESS(
                "Platform reset complete. Kept user: %s. Main rows removed: %s. Auth rows removed: %s."
                % (keeper.username, sum(main_counts.values()), sum(auth_counts.values()))
            )
        )
        for name, count in main_counts.items():
            self.stdout.write(f"  main {name}: {count}")
        for name, count in auth_counts.items():
            self.stdout.write(f"  auth {name}: {count}")

    def _counts(self) -> dict:
        return {
            "Users": User.objects.using("auth").count(),
            "UserProfile": UserProfile.objects.using("auth").count(),
            "TeacherApplication": TeacherApplication.objects.using("auth").count(),
            "Session": Session.objects.using("auth").count(),
            "Certificate": Certificate.objects.count(),
            "ChatRoom": ChatRoom.objects.count(),
            "Message": Message.objects.count(),
            "QuestionPost": QuestionPost.objects.count(),
            "ContactMessage": ContactMessage.objects.count(),
            "Report": Report.objects.count(),
            "AuditLog": AuditLog.objects.count(),
            "CourseSubmission": CourseSubmission.objects.count(),
            "CodeSubmission": CodeSubmission.objects.count(),
            "GameResult": GameResult.objects.count(),
            "QuizAttempt": QuizAttempt.objects.count(),
            "Enrollment": Enrollment.objects.count(),
            "UserProgress": UserProgress.objects.count(),
            "UserXP": UserXP.objects.count(),
            "XPTransaction": XPTransaction.objects.count(),
            "UserAchievement": UserAchievement.objects.count(),
            "DailyActivity": DailyActivity.objects.count(),
            "Notification": Notification.objects.count(),
            "HealthSnapshot": HealthSnapshot.objects.count(),
            "ErrorEvent": ErrorEvent.objects.count(),
        }

    def _reset_main_data(self) -> dict:
        counts = {}
        with transaction.atomic(using="default"):
            for model in (
                CertificateVerificationLog,
                Certificate,
                MessageReaction,
                MessageReadReceipt,
                MessageRequest,
                BlockedUser,
                Message,
                ChatMembership,
                ChatRoom,
                Vote,
                QuestionAnswer,
                QuestionPost,
                Report,
                ContactMessage,
                AuditLog,
                PlatformCounter,
                CourseSubmission,
                CodeSubmission,
                GameResult,
                QuizAttempt,
                UserAchievement,
                XPTransaction,
                UserXP,
                DailyActivity,
                UserProgress,
                Enrollment,
                Notification,
                HealthSnapshot,
                ErrorEvent,
            ):
                count = model.objects.count()
                if count:
                    model.objects.all().delete()
                    counts[model.__name__] = count

            rooms = ensure_global_rooms()
            general = next((room for room in rooms if room.slug == "general"), None)
            if general is not None:
                Message.objects.create(
                    room=general,
                    sender_uuid=None,
                    sender_username="Virus-Coding",
                    message_type=Message.Type.SYSTEM,
                    content="Hamjamiyatga xush kelibsiz! Savollaringizni odob bilan bering va bir-biringizga yordam qiling.",
                )
                counts["welcome_message"] = 1
        return counts

    def _reset_auth_data(self, keeper) -> dict:
        counts = {}

        # allauth tables are optional in some deployments.
        try:
            from allauth.account.models import EmailAddress
            from allauth.socialaccount.models import SocialAccount

            email_count = EmailAddress.objects.using("auth").exclude(user_id=keeper.pk).count()
            if email_count:
                EmailAddress.objects.using("auth").exclude(user_id=keeper.pk).delete()
                counts["EmailAddress"] = email_count
            social_count = SocialAccount.objects.using("auth").exclude(user_id=keeper.pk).count()
            if social_count:
                SocialAccount.objects.using("auth").exclude(user_id=keeper.pk).delete()
                counts["SocialAccount"] = social_count
        except Exception:  # noqa: BLE001
            pass

        with transaction.atomic(using="auth"):
            for model in (TeacherApplication, EmailVerification, LoginHistory, AuthSecurityLog):
                count = model.objects.using("auth").count()
                if count:
                    model.objects.using("auth").all().delete()
                    counts[model.__name__] = count

            backup_count = (
                TwoFactorBackupCode.objects.using("auth")
                .exclude(user_id=keeper.pk)
                .count()
            )
            if backup_count:
                TwoFactorBackupCode.objects.using("auth").exclude(user_id=keeper.pk).delete()
                counts["TwoFactorBackupCode"] = backup_count

            profile_count = (
                UserProfile.objects.using("auth").exclude(user_id=keeper.pk).count()
            )
            if profile_count:
                UserProfile.objects.using("auth").exclude(user_id=keeper.pk).delete()
                counts["UserProfile"] = profile_count

            user_count = User.objects.using("auth").exclude(pk=keeper.pk).count()
            if user_count:
                User.objects.using("auth").exclude(pk=keeper.pk).delete()
                counts["Users"] = user_count

            # A clean reset also clears stale browser sessions.
            session_count = Session.objects.using("auth").count()
            if session_count:
                Session.objects.using("auth").all().delete()
                counts["Session"] = session_count

            # Django admin log may live in the auth database.
            try:
                from django.contrib.admin.models import LogEntry

                admin_log_count = LogEntry.objects.using("auth").count()
                if admin_log_count:
                    LogEntry.objects.using("auth").all().delete()
                    counts["AdminLog"] = admin_log_count
            except Exception:  # noqa: BLE001
                pass
        return counts

    def _cleanup_files(self, keeper, avatar_paths, certificate_paths) -> None:
        for name in avatar_paths:
            self._delete_storage_file(name)
        for name in certificate_paths:
            self._delete_storage_file(name)

        keeper_avatar = ""
        profile = getattr(keeper, "profile", None)
        if profile and profile.avatar:
            keeper_avatar = profile.avatar.name.replace("\\", "/")

        avatars_root = Path(settings.MEDIA_ROOT) / "avatars"
        if avatars_root.exists():
            for file_path in avatars_root.rglob("*"):
                if not file_path.is_file():
                    continue
                relative = file_path.relative_to(settings.MEDIA_ROOT).as_posix()
                if relative != keeper_avatar:
                    file_path.unlink(missing_ok=True)

        certificates_root = Path(settings.MEDIA_ROOT) / "certificates"
        if certificates_root.exists():
            for file_path in certificates_root.rglob("*"):
                if file_path.is_file():
                    file_path.unlink(missing_ok=True)

        private_root = Path(settings.PRIVATE_MEDIA_ROOT)
        applications_root = private_root / "teacher-applications"
        if applications_root.exists():
            shutil.rmtree(applications_root, ignore_errors=True)

    @staticmethod
    def _delete_storage_file(name: str) -> None:
        if not name:
            return
        try:
            default_storage.delete(name)
        except Exception:  # noqa: BLE001
            logger.warning("Could not delete media file %s", name, exc_info=True)
