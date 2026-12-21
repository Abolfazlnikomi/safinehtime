from django.urls import path

from . import views


app_name = "study_module"
urlpatterns = [
    path("", views.index, name="index"),
    path("my-report/", views.my_report, name="my_report"),
    path("reports/", views.reports, name="reports"),
    path("reports/<int:student_id>/", views.report_detail, name="report_detail"),
    path("reports/<int:student_id>/ticket/", views.day_ticket, name="day_ticket"),
    path("<int:pk>/edit/", views.edit, name="edit"),
    path("<int:pk>/delete/", views.delete, name="delete"),
]
