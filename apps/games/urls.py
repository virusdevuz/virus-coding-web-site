from django.urls import path

from . import views

app_name = "games"

urlpatterns = [
    path("games/", views.games_list, name="list"),
    path("games/<slug:slug>/", views.game_detail, name="detail"),
    path("api/games/levels/<uuid:level_id>/submit/", views.api_submit_level, name="api_submit"),
]
