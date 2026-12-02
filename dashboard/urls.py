from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("dashboard/", views.dashboard_router, name="dashboard"),
    path("dashboard/user/", views.user_dashboard, name="user_dashboard"),
    path("notifications/", views.notifications, name="notifications"),
    path("notifications/read/", views.notifications_mark_read, name="notifications_mark_read"),
    path("dashboard/admin/", views.admin_dashboard, name="admin_dashboard"),
]
