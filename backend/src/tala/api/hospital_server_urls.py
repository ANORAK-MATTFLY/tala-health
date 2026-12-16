"""What the hospital server answers: accounts only, no analysis."""
from django.urls import path

from tala.api import central_views, errors, views

urlpatterns = [
    path("api/health", views.Health.as_view()),
    path("api/auth/login", views.Login.as_view()),
    path("api/auth/logout", views.Logout.as_view()),
    path("api/auth/pin", views.OwnPin.as_view()),
    path("api/accounts", views.Accounts.as_view()),
    path("api/accounts/<int:account_id>", views.AccountDetail.as_view()),
    path("api/events", views.Events.as_view()),
    path("api/central", central_views.Central.as_view()),
    path("api/central/items", central_views.CentralItems.as_view()),
]

handler400 = errors.bad_request
handler404 = errors.not_found
handler500 = errors.server_error
