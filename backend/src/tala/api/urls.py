from django.urls import path

from tala.api import central_views, errors, exam_views, update_views, views

urlpatterns = [
    path("api/health", views.Health.as_view()),
    path("api/auth/register", views.Register.as_view()),
    path("api/auth/login", views.Login.as_view()),
    path("api/auth/logout", views.Logout.as_view()),
    path("api/auth/pin", views.OwnPin.as_view()),
    path("api/accounts", views.Accounts.as_view()),
    path("api/accounts/<int:account_id>", views.AccountDetail.as_view()),
    path("api/events", views.Events.as_view()),
    path("api/central", central_views.Central.as_view()),
    path("api/updates", update_views.Updates.as_view()),
    path("api/updates/approval", update_views.Approval.as_view()),
    path("api/updates/preparation", update_views.Preparation.as_view()),
    path("api/updates/installer", update_views.Installer.as_view()),
    path("api/chest", views.Chest.as_view()),
    path("api/chest/analyses", views.ChestAnalyses.as_view()),
    path("api/breast/feedback", central_views.Feedback.as_view()),
    path("api/breast/analyses", views.Analyses.as_view()),
    path("api/breast/views", views.Views.as_view()),
    path("api/breast/demo-cases", views.DemoCases.as_view()),
    path("api/breast/exams", exam_views.Exams.as_view()),
    path("api/breast/exams/deletion", exam_views.Deletion.as_view()),
    path("api/breast/exams/incoming", exam_views.Incoming.as_view()),
    path("api/breast/exams/deleted", exam_views.Deleted.as_view()),
    path("api/breast/exams/<str:exam_id>", exam_views.ExamDetail.as_view()),
    path("api/breast/exams/<str:exam_id>/outcome", exam_views.Outcome.as_view()),
    path("api/breast/demo-cases/<str:case_id>/analyses", views.DemoCaseAnalyses.as_view()),
]

handler400 = errors.bad_request
handler404 = errors.not_found
handler500 = errors.server_error
