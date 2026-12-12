from django.urls import path

from . import views

app_name = "classrooms"

urlpatterns = [
    path("teacher/classes/", views.teacher_dashboard, name="teacher_dashboard"),
    path("teacher/classes/new/", views.class_create, name="teacher_class_create"),
    path("teacher/classes/templates/", views.template_list, name="teacher_templates"),
    path("teacher/classes/templates/<uuid:template_id>/delete/", views.template_delete, name="teacher_template_delete"),
    path("teacher/classes/<uuid:class_id>/", views.class_detail, name="teacher_class_detail"),
    path("teacher/classes/<uuid:class_id>/gradebook/", views.gradebook, name="teacher_gradebook"),
    path("teacher/classes/<uuid:class_id>/gradebook/bulk/", views.bulk_grade, name="teacher_bulk_grade"),
    path("teacher/classes/<uuid:class_id>/attendance/", views.attendance, name="teacher_attendance"),
    path("teacher/classes/<uuid:class_id>/edit/", views.class_edit, name="teacher_class_edit"),
    path("teacher/classes/<uuid:class_id>/rotate/", views.rotate_invite, name="teacher_class_rotate"),
    path("teacher/classes/<uuid:class_id>/archive/", views.archive_class, name="teacher_class_archive"),
    path("teacher/classes/<uuid:class_id>/assignments/new/", views.assignment_create, name="teacher_assignment_create"),
    path("teacher/classes/assignments/<uuid:assignment_id>/", views.assignment_detail, name="teacher_assignment_detail"),
    path("teacher/classes/submissions/<int:submission_id>/grade/", views.grade_submission, name="teacher_grade"),
    path("teacher/classes/<uuid:class_id>/announcement/", views.class_announcement, name="teacher_announcement"),
    path("teacher/classes/<uuid:class_id>/export/", views.export_class_csv, name="teacher_export"),
    path("classes/", views.student_classes, name="student_classes"),
    path("classes/join/", views.student_join, name="student_join"),
    path("classes/<uuid:class_id>/", views.student_class_detail, name="student_class_detail"),
    path("classes/assignments/<uuid:assignment_id>/", views.student_assignment, name="student_assignment"),
]
