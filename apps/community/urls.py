from django.urls import path

from . import views

app_name = "community"

urlpatterns = [
    path("community/", views.question_list, name="list"),
    path("community/ask/", views.ask_page, name="ask"),
    path("community/ask/submit/", views.ask_question, name="ask_submit"),
    path("community/questions/<slug:slug>/", views.question_detail, name="detail"),
    path("community/questions/<slug:slug>/answer/", views.add_answer, name="add_answer"),
    path("community/questions/<slug:slug>/accept/<uuid:answer_id>/", views.accept_answer, name="accept_answer"),
    path("community/vote/", views.vote, name="vote"),
    path("community/report/", views.report_content, name="report"),
]
