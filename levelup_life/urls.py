from django.contrib import admin
from django.http import HttpResponse
from django.urls import include, path


def healthz(request):
    """Plain 'ok' for Render's health check; touches no database and needs no login."""
    return HttpResponse("ok", content_type="text/plain")


urlpatterns = [
    path("healthz/", healthz, name="healthz"),
    path("django-admin/", admin.site.urls),
    path("accounts/", include("accounts.urls")),
    path("habits/", include("habits.urls")),
    path("", include("dashboard.urls")),
]
