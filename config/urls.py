"""Root URL configuration for Virus-Coding."""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from apps.core import views as core_views

admin.site.site_header = "Virus-Coding emergency admin"
admin.site.site_title = "Virus-Coding"
admin.site.index_title = "Server administration"

urlpatterns = [
    path("django-admin/", admin.site.urls),
    path("", include("apps.core.urls")),
    path("", include("apps.analytics.urls")),
    path("", include("apps.accounts.urls")),
    path("", include("apps.courses.teacher_urls")),
    path("", include("apps.classrooms.urls")),
    path("", include("apps.lessons.urls")),
    path("", include("apps.quizzes.urls")),
    path("", include("apps.coding.urls")),
    path("", include("apps.games.urls")),
    path("", include("apps.gamification.urls")),
    path("", include("apps.leaderboard.urls")),
    path("", include("apps.community.urls")),
    path("", include("apps.chat.urls")),
    path("", include("apps.notifications.urls")),
    path("", include("apps.certificates.urls")),
    path("", include("apps.dashboard.urls")),
    path("", include("apps.control_panel.urls")),
    # django-allauth's default Google callback:
    # https://coding.virusdev.uz/accounts/google/login/callback/
    path("accounts/", include("allauth.socialaccount.providers.google.urls")),
    path("accounts/", include("allauth.socialaccount.urls")),
]

handler403 = "apps.core.views.custom_403"
handler404 = "apps.core.views.custom_404"
handler500 = "apps.core.views.custom_500"

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.BASE_DIR / "static")
