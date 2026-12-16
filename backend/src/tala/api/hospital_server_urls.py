"""What the hospital server answers: accounts only, no analysis."""
from django.urls import path

from tala.api import errors, views

urlpatterns = [
    path("api/health", views.Health.as_view()),
    path("api/auth/login", views.Login.as_view()),
    path("api/auth/logout", views.Logout.as_view()),
]

handler400 = errors.bad_request
handler404 = errors.not_found
handler500 = errors.server_error
