from django.urls import path

from . import views

urlpatterns = [
    path("", views.habit_list, name="habit_list"),
    path("new/", views.habit_create, name="habit_create"),
    path("<int:pk>/", views.habit_detail, name="habit_detail"),
    path("<int:pk>/edit/", views.habit_edit, name="habit_edit"),
    path("<int:pk>/delete/", views.habit_delete, name="habit_delete"),
    path("<int:pk>/toggle/", views.habit_toggle, name="habit_toggle"),
    path("<int:pk>/complete/", views.habit_complete, name="habit_complete"),
    path("completions/<int:pk>/undo/", views.completion_undo, name="completion_undo"),
]
