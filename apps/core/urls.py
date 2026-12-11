from django.urls import path

from . import seo, views

app_name = "core"

urlpatterns = [
    path("", views.home, name="home"),
    path("about/", views.about, name="about"),
    path("roadmaps/<slug:category>/", views.roadmaps, name="roadmap"),
    path("courses/", views.courses_list, name="courses"),
    path("courses/<slug:slug>/", views.course_detail, name="course_detail"),
    path("help/", views.help_center, name="help"),
    path("contact/", views.contact, name="contact"),
    path("privacy/", views.privacy, name="privacy"),
    path("terms/", views.terms, name="terms"),
    path("search/", views.search, name="search"),
    path("robots.txt", seo.robots_txt, name="robots_txt"),
    path("sitemap.xml", seo.sitemap_xml, name="sitemap"),
    path("offline/", views.offline, name="offline"),
    path("service-worker.js", views.service_worker, name="service_worker"),
    path("announcements/<uuid:announcement_id>/dismiss/", views.dismiss_announcement, name="announcement_dismiss"),
    path("i18n/switch/", views.set_language, name="set_language"),
    path("theme/", views.set_theme, name="set_theme"),
    path("health/", views.health_overall, name="health"),
    path("health/live/", views.health_live, name="health_live"),
    path("health/ready/", views.health_ready, name="health_ready"),
]
