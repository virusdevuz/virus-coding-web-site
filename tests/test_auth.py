from __future__ import annotations

import re

import pyotp
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import mail
from django.test import Client, override_settings
from django.urls import reverse

from apps.accounts.models import AuthSecurityLog, EmailVerification, LoginHistory
from apps.accounts.services import RateLimitError, send_verification_code
from apps.notifications.models import Notification
from .base import DualDBTestCase, make_user

User = get_user_model()


class RegistrationAndVerificationTests(DualDBTestCase):
    def test_registration_sends_hashed_six_digit_code_and_verifies(self):
        response = self.client.post(
            reverse("accounts:register"),
            {
                "username": "new_coder",
                "email": "new_coder@example.com",
                "password1": "Strong!Passw0rd42",
                "password2": "Strong!Passw0rd42",
                "terms": "on",
                "website": "",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("accounts:verify_email"), response.url)
        user = User.objects.using("auth").get(username="new_coder")
        self.assertFalse(user.is_active)
        self.assertFalse(user.is_email_verified)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("Virus-Coding", mail.outbox[0].body)
        html = next(content for content, mimetype in mail.outbox[0].alternatives if mimetype == "text/html")
        self.assertIn("Virus-Coding", html)
        self.assertIn("/static/images/logo-email.png", html)
        match = re.search(r"\b(\d{6})\b", mail.outbox[0].body)
        self.assertIsNotNone(match)
        raw_code = match.group(1)
        record = EmailVerification.objects.using("auth").get(user=user)
        self.assertNotEqual(record.code_hash, raw_code)
        self.assertTrue(record.expires_at)
        response = self.client.get(reverse("accounts:verify_email"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "new_coder@example.com")
        response = self.client.post(reverse("accounts:verify_email"), {"code": raw_code})
        self.assertEqual(response.status_code, 302)
        user.refresh_from_db()
        self.assertTrue(user.is_active)
        self.assertTrue(user.is_email_verified)
        record.refresh_from_db()
        self.assertIsNotNone(record.used_at)
        session = self.client.session
        self.assertEqual(str(session["_auth_user_id"]), str(user.pk))

    def test_password_requirements_checklist_is_rendered(self):
        response = self.client.get(reverse("accounts:register"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Parol talablari")
        for rule in (
            "length",
            "upper",
            "lower",
            "number",
            "symbol",
            "not_numeric",
            "not_similar",
        ):
            self.assertContains(response, f'data-password-rule="{rule}"')

    def test_duplicate_username_and_email_are_rejected_case_insensitively(self):
        make_user(username="ExistingUser", email="existing@example.com")
        response = self.client.post(
            reverse("accounts:register"),
            {
                "username": "existinguser",
                "email": "EXISTING@example.com",
                "password1": "Strong!Passw0rd42",
                "password2": "Strong!Passw0rd42",
                "terms": "on",
                "website": "",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "allaqachon band")

    def test_verification_resend_is_rate_limited(self):
        user = make_user(active=False, verified=False)
        send_verification_code(user, ip_address="127.0.0.1")
        with self.assertRaises(RateLimitError):
            send_verification_code(user, ip_address="127.0.0.1")

    def test_expired_and_over_attempt_verification_codes_fail(self):
        user = make_user(active=False, verified=False)
        code = "123456"
        record, raw = EmailVerification.issue(user)
        for _ in range(4):
            ok, reason = record.verify("000000")
            self.assertFalse(ok)
        ok, reason = record.verify("000000")
        self.assertFalse(ok)
        self.assertEqual(reason, "too_many_attempts")
        record.refresh_from_db()
        ok, reason = record.verify(raw)
        self.assertFalse(ok)
        self.assertEqual(reason, "too_many_attempts")


class LoginAndPasswordTests(DualDBTestCase):
    def test_login_by_email_and_username_with_history(self):
        user = make_user(username="login_user", email="login@example.com")
        for identifier in ("login@example.com", "LOGIN_USER"):
            self.client.logout()
            response = self.client.post(
                reverse("accounts:login"),
                {"identifier": identifier, "password": "Strong!Passw0rd42"},
            )
            self.assertEqual(response.status_code, 302)
            self.assertTrue(LoginHistory.objects.using("auth").filter(user=user, success=True).exists())

    def test_wrong_password_is_rejected_and_logged(self):
        make_user(username="wrongpass", email="wrongpass@example.com")
        response = self.client.post(
            reverse("accounts:login"),
            {"identifier": "wrongpass@example.com", "password": "incorrect"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertTrue(LoginHistory.objects.using("auth").filter(success=False).exists())

    def test_optional_two_factor_login(self):
        user = make_user(username="twofa_user", email="twofa@example.com")
        secret = pyotp.random_base32()
        user.totp_secret = secret
        user.two_factor_enabled = True
        user.save(using="auth")
        response = self.client.post(
            reverse("accounts:login"),
            {"identifier": "twofa@example.com", "password": "Strong!Passw0rd42"},
        )
        self.assertRedirects(response, reverse("accounts:two_factor_login"), fetch_redirect_response=False)
        self.assertNotIn("_auth_user_id", self.client.session)
        response = self.client.post(reverse("accounts:two_factor_login"), {"code": pyotp.TOTP(secret).now()})
        self.assertEqual(response.status_code, 302)
        self.assertIn("_auth_user_id", self.client.session)

    def test_suspicious_login_creates_security_alert(self):
        user = make_user(username="suspicious", email="suspicious@example.com")
        LoginHistory.objects.using("auth").create(
            user=user,
            ip_address="192.0.2.10",
            user_agent="Older known device",
            success=True,
        )
        response = self.client.post(
            reverse("accounts:login"),
            {"identifier": "suspicious@example.com", "password": "Strong!Passw0rd42"},
            REMOTE_ADDR="198.51.100.77",
            HTTP_USER_AGENT="New Browser",
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(AuthSecurityLog.objects.using("auth").filter(user=user, event="suspicious_login").exists())
        self.assertTrue(Notification.objects.filter(recipient_uuid=user.uuid, kind="security").exists())
        self.assertTrue(any("kirish aniqlandi" in message.subject for message in mail.outbox))
        security_mail = next(message for message in mail.outbox if "kirish aniqlandi" in message.subject)
        security_html = next(content for content, mimetype in security_mail.alternatives if mimetype == "text/html")
        self.assertIn("Xavfsizlik sozlamalari", security_html)
        self.assertIn("/static/images/logo-email.png", security_html)

    def test_password_reset_flow_sends_single_use_link(self):
        user = make_user(username="reset_user", email="reset@example.com")
        response = self.client.post(reverse("accounts:password_reset"), {"email": user.email})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("http://testserver/auth/password-reset/", mail.outbox[0].body)
        self.assertNotIn("localhost", mail.outbox[0].body)
        reset_html = next(content for content, mimetype in mail.outbox[0].alternatives if mimetype == "text/html")
        self.assertIn("Yangi parol o‘rnatish", reset_html)
        self.assertIn("http://testserver/static/images/logo-email.png", reset_html)
        match = re.search(r"/auth/password-reset/[^/\s]+/[^/\s]+/", mail.outbox[0].body)
        self.assertIsNotNone(match)
        path = match.group(0)
        response = self.client.get(path)
        self.assertEqual(response.status_code, 302)
        reset_url = response.url
        response = self.client.post(
            reset_url,
            {"new_password1": "Another!Strong42", "new_password2": "Another!Strong42"},
        )
        self.assertEqual(response.status_code, 302)
        user.refresh_from_db()
        self.assertTrue(user.check_password("Another!Strong42"))

    @override_settings(SITE_URL="http://127.0.0.1:8000")
    def test_password_reset_uses_request_host_when_site_url_is_loopback(self):
        user = make_user(username="lan_reset_user", email="lan_reset@example.com")
        response = self.client.post(
            reverse("accounts:password_reset"), {"email": user.email}
        )
        self.assertEqual(response.status_code, 302)
        self.assertIn(
            "http://testserver/auth/password-reset/", mail.outbox[0].body
        )
        self.assertNotIn("127.0.0.1:8000", mail.outbox[0].body)

    def test_inactive_account_redirects_to_email_verification(self):
        user = make_user(username="pending", email="pending@example.com", active=False, verified=False)
        response = self.client.post(
            reverse("accounts:login"),
            {"identifier": "pending@example.com", "password": "Strong!Passw0rd42"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("accounts:verify_email"))
        self.assertEqual(self.client.session["pending_user_id"], str(user.pk))


class GoogleConfigurationTests(DualDBTestCase):
    def test_google_provider_is_configured_or_explicitly_disabled(self):
        provider = settings.SOCIALACCOUNT_PROVIDERS["google"]
        self.assertIn("SCOPE", provider)
        self.assertEqual(reverse("google_login"), "/accounts/google/login/")
        self.assertEqual(reverse("google_callback"), "/accounts/google/login/callback/")
        response = self.client.get(reverse("accounts:login"))
        if settings.GOOGLE_OAUTH_ENABLED:
            self.assertContains(response, "Google bilan davom etish")
        else:
            self.assertContains(response, "sozlanmagan")

    def test_password_hasher_is_argon2_in_application_settings(self):
        # TEST_SETTINGS replaces hashers for speed, but production config is checked here.
        from config.settings import base

        self.assertEqual(base.PASSWORD_HASHERS[0], "django.contrib.auth.hashers.Argon2PasswordHasher")
