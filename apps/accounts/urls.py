from django.contrib.auth import views as auth_views
from django.urls import path, reverse_lazy

from . import views
from .forms import SitePasswordResetForm

app_name = "accounts"

urlpatterns = [
    path(
        "auth/password-reset/",
        auth_views.PasswordResetView.as_view(
            template_name="accounts/password_reset.html",
            form_class=SitePasswordResetForm,
            email_template_name="emails/password_reset.txt",
            html_email_template_name="emails/password_reset.html",
            subject_template_name="emails/password_reset_subject.txt",
            success_url=reverse_lazy("accounts:password_reset_done"),
        ),
        name="password_reset",
    ),
    path(
        "auth/password-reset/sent/",
        auth_views.PasswordResetDoneView.as_view(template_name="accounts/password_reset_done.html"),
        name="password_reset_done",
    ),
    path(
        "auth/password-reset/<uidb64>/<token>/",
        auth_views.PasswordResetConfirmView.as_view(
            template_name="accounts/password_reset_confirm.html",
            success_url=reverse_lazy("accounts:password_reset_complete"),
        ),
        name="password_reset_confirm",
    ),
    path(
        "auth/password-reset/complete/",
        auth_views.PasswordResetCompleteView.as_view(template_name="accounts/password_reset_complete.html"),
        name="password_reset_complete",
    ),
    path("auth/register/", views.register_view, name="register"),
    path("auth/login/", views.login_view, name="login"),
    path("auth/logout/", views.logout_view, name="logout"),
    path("teacher/apply/", views.teacher_apply, name="teacher_apply"),
    path(
        "teacher/application/<uuid:application_id>/document/<str:side>/",
        views.teacher_application_document,
        name="teacher_application_document",
    ),
    path("auth/verify-email/", views.verify_email_view, name="verify_email"),
    path("auth/verify-email/resend/", views.resend_verification_pending_view, name="resend_pending"),
    path("auth/verify-email/resend/authenticated/", views.resend_verification_view, name="resend"),
    path("auth/2fa/verify/", views.two_factor_login_view, name="two_factor_login"),
    path("auth/2fa/setup/", views.two_factor_setup_view, name="two_factor_setup"),
    path("auth/2fa/disable/", views.two_factor_disable_view, name="two_factor_disable"),
    path("auth/2fa/recovery-codes/", views.two_factor_recovery_view, name="two_factor_recovery_codes"),
    path("auth/export/", views.account_export_view, name="export"),
    path("auth/google/disconnect/", views.google_disconnect_view, name="google_disconnect"),
    path("auth/delete/", views.delete_account_view, name="delete"),
    path("auth/login-history/", views.login_history_view, name="login_history"),
]
