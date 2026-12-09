from __future__ import annotations

import json
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse
from xml.etree import ElementTree as ET

from allauth.account.models import EmailAddress
from allauth.socialaccount.internal.flows.connect import validate_disconnect
from allauth.socialaccount.models import SocialAccount, SocialLogin
from django.conf import settings
from django.contrib.auth import authenticate
from django.contrib.auth.models import AnonymousUser
from django.contrib.sessions.backends.db import SessionStore
from django.core.exceptions import ValidationError
from django.db import connections, router
from django.test import RequestFactory, override_settings
from django.urls import reverse

from apps.accounts.adapters import VirusSocialAccountAdapter
from apps.gamification.models import UserXP

from .base import DualDBTestCase, make_user

DUMMY_PROVIDERS = {
    "google": {
        "APP": {
            "client_id": "test-client.apps.googleusercontent.com",
            "secret": "dummy-test-secret-not-real",
            "key": "",
        },
        "SCOPE": ["openid", "email", "profile"],
        "AUTH_PARAMS": {"access_type": "online", "prompt": "select_account"},
        "OAUTH_PKCE_ENABLED": True,
        "VERIFIED_EMAIL": True,
    }
}


def _google_sociallogin(email: str, *, verified: bool = True, uid: str = "google-test-uid"):
    request = RequestFactory().get("/")
    adapter = VirusSocialAccountAdapter()
    provider = adapter.get_provider(request, "google")
    account = SocialAccount(
        provider="google",
        uid=uid,
        extra_data={
            "sub": uid,
            "email": email,
            "email_verified": verified,
            "name": "Google Test User",
            "picture": "https://example.com/avatar.png",
        },
    )
    return SocialLogin(
        provider=provider,
        account=account,
        email_addresses=[EmailAddress(email=email, verified=verified, primary=True)],
    )


@override_settings(GOOGLE_OAUTH_ENABLED=True, SOCIALACCOUNT_PROVIDERS=DUMMY_PROVIDERS)
class GoogleOAuthTests(DualDBTestCase):
    def test_provider_configuration_scopes_pkce_and_callback(self):
        provider = settings.SOCIALACCOUNT_PROVIDERS["google"]
        self.assertEqual(set(provider["SCOPE"]), {"openid", "email", "profile"})
        self.assertTrue(provider["OAUTH_PKCE_ENABLED"])
        self.assertEqual(
            reverse("google_callback"),
            "/accounts/google/login/callback/",
        )
        self.assertEqual(reverse("google_login"), "/accounts/google/login/")
        self.assertTrue(settings.SOCIALACCOUNT_EMAIL_AUTHENTICATION)
        self.assertTrue(settings.SOCIALACCOUNT_EMAIL_AUTHENTICATION_AUTO_CONNECT)
        self.assertFalse(settings.SOCIALACCOUNT_STORE_TOKENS)

    def test_login_and_register_show_official_google_button(self):
        for name in ("accounts:login", "accounts:register"):
            response = self.client.get(reverse(name))
            self.assertEqual(response.status_code, 200)
            html = response.content.decode()
            self.assertIn("google-auth-btn", html)
            self.assertIn('fill="#4285F4"', html)
            self.assertIn('action="/accounts/google/login/?process=login', html)
            self.assertIn('method="post"', html)
            self.assertNotIn("GOCSPX-", html)

    def test_provider_login_get_is_branded_and_post_starts_oauth(self):
        url = reverse("google_login") + "?process=login"
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Google orqali kirish")
        self.assertContains(response, "google-auth-btn")

        response = self.client.post(url, secure=True)
        self.assertEqual(response.status_code, 302)
        parsed = urlparse(response["Location"])
        self.assertEqual(parsed.netloc, "accounts.google.com")
        query = parse_qs(parsed.query)
        self.assertEqual(set(query["scope"][0].split()), {"openid", "email", "profile"})
        self.assertEqual(
            query["redirect_uri"][0],
            "https://testserver/accounts/google/login/callback/",
        )
        self.assertIn("state", query)
        self.assertIn("code_challenge", query)
        self.assertEqual(query["code_challenge_method"], ["S256"])

    def test_new_google_user_is_student_without_privileges(self):
        adapter = VirusSocialAccountAdapter()
        request = RequestFactory().get("/")
        request.user = AnonymousUser()
        request.session = SessionStore()
        sociallogin = _google_sociallogin("new-google@example.com", uid="google-new-user")
        sociallogin.user = adapter.new_user(request, sociallogin)
        adapter.populate_user(
            request,
            sociallogin,
            {
                "email": "new-google@example.com",
                "username": "new-google",
                "email_verified": True,
                "first_name": "New",
                "last_name": "User",
            },
        )
        user = adapter.save_user(request, sociallogin, form=None)
        user.refresh_from_db(using="auth")
        self.assertEqual(user.role, user.Role.STUDENT)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertTrue(user.is_active)
        self.assertTrue(user.is_email_verified)
        self.assertTrue(SocialAccount.objects.using("auth").filter(user=user, provider="google").exists())
        self.assertIsNotNone(user.profile)
        self.assertTrue(UserXP.objects.filter(user_uuid=user.uuid).exists())
        self.assertEqual(UserXP.objects.get(user_uuid=user.uuid).total_xp, 0)

    @override_settings(ALLOWED_HOSTS=["coding.virusdev.uz"])
    def test_production_callback_uri_matches_google_console(self):
        response = self.client.post(
            reverse("google_login") + "?process=login",
            secure=True,
            HTTP_HOST="coding.virusdev.uz",
        )
        self.assertEqual(response.status_code, 302)
        query = parse_qs(urlparse(response["Location"]).query)
        self.assertEqual(
            query["redirect_uri"][0],
            "https://coding.virusdev.uz/accounts/google/login/callback/",
        )

    def test_callback_completes_login_with_mocked_google_exchange(self):
        start = self.client.post(reverse("google_login") + "?process=login", secure=True)
        self.assertEqual(start.status_code, 302)
        state = parse_qs(urlparse(start["Location"]).query)["state"][0]

        adapter = VirusSocialAccountAdapter()
        request = RequestFactory().get("/")
        request.user = AnonymousUser()
        request.session = SessionStore()
        sociallogin = _google_sociallogin("callback-user@example.com", uid="google-callback")
        sociallogin.user = adapter.new_user(request, sociallogin)
        adapter.populate_user(
            request,
            sociallogin,
            {
                "email": "callback-user@example.com",
                "username": "callback-user",
                "email_verified": True,
                "first_name": "Callback",
                "last_name": "User",
            },
        )

        with patch(
            "allauth.socialaccount.providers.google.views.GoogleOAuth2Adapter.get_access_token_data",
            return_value={"access_token": "mocked-access-token"},
        ), patch(
            "allauth.socialaccount.providers.google.views.GoogleOAuth2Adapter.complete_login",
            return_value=sociallogin,
        ):
            response = self.client.get(
                reverse("google_callback") + "?code=mocked-code&state=" + state
            )

        self.assertEqual(response.status_code, 302)
        self.assertTrue(
            type(sociallogin.user).objects.using("auth")
            .filter(email="callback-user@example.com")
            .exists()
        )
        self.assertTrue(
            SocialAccount.objects.using("auth")
            .filter(uid="google-callback", provider="google")
            .exists()
        )

    def test_verified_google_email_auto_links_normal_account(self):
        user = make_user(username="google-link-normal", email="normal@example.com")
        EmailAddress.objects.using("auth").create(
            user=user, email=user.email, verified=True, primary=True
        )
        login = _google_sociallogin(user.email, uid="google-normal")
        linked = VirusSocialAccountAdapter().authenticate_by_email(login)
        self.assertIsNotNone(linked)
        self.assertEqual(linked[0].pk, user.pk)

    def test_unverified_google_email_does_not_auto_link(self):
        user = make_user(username="google-link-unverified", email="unverified@example.com")
        EmailAddress.objects.using("auth").create(
            user=user, email=user.email, verified=True, primary=True
        )
        login = _google_sociallogin(user.email, verified=False, uid="google-unverified")
        self.assertIsNone(VirusSocialAccountAdapter().authenticate_by_email(login))

    def test_privileged_account_is_not_auto_linked(self):
        admin = make_user(
            username="google-admin",
            email="admin-google@example.com",
            role="administrator",
            is_staff=True,
        )
        EmailAddress.objects.using("auth").create(
            user=admin, email=admin.email, verified=True, primary=True
        )
        login = _google_sociallogin(admin.email, uid="google-admin")
        self.assertIsNone(VirusSocialAccountAdapter().authenticate_by_email(login))

    def test_google_only_account_cannot_disconnect_last_login_method(self):
        user = make_user(username="google-only-disconnect", password=None)
        account = SocialAccount.objects.using("auth").create(
            user=user,
            provider="google",
            uid="google-only-disconnect-uid",
            extra_data={"email": user.email},
        )
        request = RequestFactory().get("/")
        with self.assertRaises(ValidationError):
            validate_disconnect(request, account)

    def test_settings_shows_linked_google_account_and_disconnect_action(self):
        user = make_user(username="google-settings")
        SocialAccount.objects.using("auth").create(
            user=user,
            provider="google",
            uid="google-settings-uid",
            extra_data={"email": user.email, "name": "Settings User"},
        )
        self.client.force_login(user)
        response = self.client.get(reverse("dashboard:settings") + "?tab=security")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Google akkauntni uzish")
        self.assertContains(response, user.email)

    def test_disconnect_view_removes_linked_google_account(self):
        user = make_user(username="google-disconnect-view")
        EmailAddress.objects.using("auth").create(
            user=user, email=user.email, verified=True, primary=True
        )
        SocialAccount.objects.using("auth").create(
            user=user,
            provider="google",
            uid="google-disconnect-view-uid",
            extra_data={"email": user.email},
        )
        self.client.force_login(user)
        response = self.client.post(reverse("accounts:google_disconnect"))
        self.assertEqual(response.status_code, 302)
        self.assertFalse(
            SocialAccount.objects.using("auth").filter(user=user, provider="google").exists()
        )
        self.client.logout()
        self.assertIsNotNone(
            authenticate(username=user.username, password="Strong!Passw0rd42")
        )

    def test_google_only_account_can_be_deleted_without_password(self):
        user = make_user(username="google-delete", password=None)
        SocialAccount.objects.using("auth").create(
            user=user,
            provider="google",
            uid="google-delete-uid",
            extra_data={"email": user.email},
        )
        uuid = user.uuid
        self.client.force_login(user)
        response = self.client.post(
            reverse("accounts:delete"),
            {"confirmation": "DELETE"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertFalse(
            type(user).objects.using("auth").filter(pk=uuid).exists()
        )
        self.assertFalse(
            SocialAccount.objects.using("auth").filter(user_id=uuid).exists()
        )

    def test_account_export_includes_connected_google_account(self):
        user = make_user(username="google-export")
        SocialAccount.objects.using("auth").create(
            user=user,
            provider="google",
            uid="google-export-uid",
            extra_data={"email": user.email, "name": "Export User", "picture": "https://example.com/x.png"},
        )
        self.client.force_login(user)
        response = self.client.get(reverse("accounts:export"))
        self.assertEqual(response.status_code, 200)
        payload = json.loads(response.content)
        self.assertEqual(payload["security"]["connected_accounts"][0]["provider"], "google")
        self.assertEqual(payload["security"]["connected_accounts"][0]["email"], user.email)


class OAuthDatabaseRoutingTests(DualDBTestCase):
    def test_socialaccount_is_routed_to_auth_database(self):
        self.assertEqual(router.db_for_read(SocialAccount), "auth")
        self.assertEqual(router.db_for_write(SocialAccount), "auth")
        self.assertEqual(SocialAccount.objects.db, "auth")
        self.assertTrue(
            connections["auth"].settings_dict["NAME"].startswith("test_")
        )
        self.assertTrue(
            connections["default"].settings_dict["NAME"].startswith("test_")
        )


class LegalAndIndexingTests(DualDBTestCase):
    def test_privacy_and_terms_are_public_and_indexable(self):
        for name in ("core:privacy", "core:terms"):
            response = self.client.get(reverse(name))
            self.assertEqual(response.status_code, 200)
            html = response.content.decode()
            self.assertIn("index, follow", html)
            self.assertNotIn("noindex", html)

    def test_privacy_has_google_limited_use_and_deletion_details(self):
        response = self.client.get(reverse("core:privacy"))
        self.assertContains(response, "Google API Services User Data Policy")
        self.assertContains(response, "Limited Use")
        self.assertContains(response, "Google akkauntni uzish")
        self.assertContains(response, "Ma'lumotlar eksporti")
        self.assertContains(response, "OnlineCompiler")
        self.assertContains(response, "support@virus-coding.uz")

    def test_footer_contains_legal_links(self):
        response = self.client.get(reverse("core:home"))
        self.assertContains(response, reverse("core:privacy"))
        self.assertContains(response, reverse("core:terms"))

    def test_sitemap_and_robots_include_legal_and_block_oauth(self):
        response = self.client.get("/sitemap.xml")
        root = ET.fromstring(response.content)
        locations = {
            element.text
            for element in root.findall(
                "{http://www.sitemaps.org/schemas/sitemap/0.9}url/{http://www.sitemaps.org/schemas/sitemap/0.9}loc"
            )
        }
        self.assertIn("https://coding.virusdev.uz/privacy/", locations)
        self.assertIn("https://coding.virusdev.uz/terms/", locations)

        robots = self.client.get("/robots.txt").content.decode()
        self.assertIn("Disallow: /accounts/", robots)
        self.assertNotIn("Disallow: /privacy/", robots)
        self.assertNotIn("Disallow: /terms/", robots)

    def test_oauth_paths_are_not_indexable(self):
        response = self.client.get(reverse("google_login"))
        self.assertIn("noindex, nofollow, noarchive", response["X-Robots-Tag"])
        self.assertContains(response, "noindex, nofollow")
