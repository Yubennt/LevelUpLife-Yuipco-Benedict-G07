from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.decorators import member_required

from .forms import HabitForm
from .models import Frequency, Habit, Tag
from .services import HabitError, activate_habit, deactivate_habit, soft_delete_habit


def get_own_habit(request, pk):
    """BR-06: users can only reach their own habits; anything else is a 404."""
    return get_object_or_404(Habit.objects.prefetch_related("tags"), pk=pk, user=request.user)


@member_required
def habit_list(request):
    """Read: the signed-in user's own habits, with search and filters (F-07)."""
    habits = Habit.objects.filter(user=request.user).prefetch_related("tags")
    q = request.GET.get("q", "").strip()
    frequency = request.GET.get("frequency", "")
    status = request.GET.get("status", "")
    tag = request.GET.get("tag", "")
    if q:
        habits = habits.filter(title__icontains=q)
    if frequency in Frequency.values:
        habits = habits.filter(frequency=frequency)
    if status == "active":
        habits = habits.filter(is_active=True)
    elif status == "inactive":
        habits = habits.filter(is_active=False)
    if tag.isdigit():
        habits = habits.filter(tags__id=int(tag), tags__user=request.user)
    context = {
        "habits": habits.order_by("-is_active", "title"),
        "user_tags": Tag.objects.filter(user=request.user),
        "frequencies": Frequency.choices,
        "filters": {"q": q, "frequency": frequency, "status": status, "tag": tag},
        "is_filtered": any([q, frequency, status, tag]),
    }
    return render(request, "habits/list.html", context)


@member_required
def habit_create(request):
    form = HabitForm(request.POST if request.method == "POST" else None, user=request.user)
    if request.method == "POST":
        if form.is_valid():
            habit = form.save()
            messages.success(request, f"Habit “{habit.title}” created. Each completion earns {habit.xp_reward} XP.")
            return redirect("habit_list")
        messages.error(request, "Please fix the errors below.")
    return render(request, "habits/form.html", {"form": form, "heading": "New habit", "submit_label": "Create habit"})


@member_required
def habit_detail(request, pk):
    habit = get_own_habit(request, pk)
    return render(request, "habits/detail.html", {"habit": habit})


@member_required
def habit_edit(request, pk):
    habit = get_own_habit(request, pk)
    form = HabitForm(request.POST if request.method == "POST" else None, instance=habit, user=request.user)
    if request.method == "POST":
        if form.is_valid():
            form.save()
            messages.success(request, f"Habit “{habit.title}” updated.")
            return redirect("habit_detail", pk=habit.pk)
        messages.error(request, "Please fix the errors below.")
    return render(request, "habits/form.html", {"form": form, "heading": f"Edit “{habit.title}”", "submit_label": "Save changes"})


@member_required
def habit_delete(request, pk):
    habit = get_own_habit(request, pk)
    if request.method == "POST":
        soft_delete_habit(habit)
        messages.success(request, f"Habit “{habit.title}” deleted. Your completion history and XP are kept.")
        return redirect("habit_list")
    return render(request, "habits/confirm_delete.html", {"habit": habit})


@member_required
@require_POST
def habit_toggle(request, pk):
    habit = get_own_habit(request, pk)
    try:
        if habit.is_active:
            deactivate_habit(habit)
            messages.success(request, f"“{habit.title}” is now inactive. It won\u2019t appear in your daily list.")
        else:
            activate_habit(habit)
            messages.success(request, f"“{habit.title}” is active again.")
    except HabitError as exc:
        messages.error(request, str(exc))
    return redirect("habit_detail", pk=habit.pk)
