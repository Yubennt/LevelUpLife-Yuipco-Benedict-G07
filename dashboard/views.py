from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.db.models import F, OuterRef, Subquery, Sum
from django.db.models.functions import Coalesce
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST
from django.utils import timezone

from accounts.decorators import admin_required, member_required
from gamification.models import Level, LevelUpNotification
from habits.models import Habit, HabitCompletion
from gamification.services import level_progress, todays_habits
from habits.views import redirect_back

User = get_user_model()


def home(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    return render(request, "landing.html")


@login_required
def dashboard_router(request):
    """After login, each user goes to the dashboard for their role (staff = admin)."""
    return redirect("admin_dashboard" if request.user.is_staff else "user_dashboard")


@member_required
def user_dashboard(request):
    items = todays_habits(request.user)
    context = {
        "progress": level_progress(request.user),
        "items": items,
        "done_count": sum(1 for i in items if i["done"]),
        "habit_count": len(items),
        "best_streak": max((i["streak"] for i in items), default=0),
    }
    return render(request, "dashboard/user.html", context)


@admin_required
def admin_dashboard(request):
    """Baseline health indicators and a quick integrity check (F-12), plus account overview (F-11)."""
    week_ago = timezone.now() - timedelta(days=7)
    expected_level = Level.objects.filter(xp_required__lte=OuterRef("total_xp")).order_by("-level_number").values("level_number")[:1]
    mismatched = User.objects.annotate(expected=Subquery(expected_level)).exclude(current_level=F("expected"))
    users = User.objects.all()
    # F-12: a user's total XP must equal the sum of the XP stored on their completions
    xp_mismatches = User.objects.annotate(earned=Coalesce(Sum("completions__xp_earned"), 0)).exclude(total_xp=F("earned"))
    context = {
        "habit_total": Habit.objects.count(),
        "habit_active": Habit.objects.filter(is_active=True).count(),
        "completions_24h": HabitCompletion.objects.filter(completed_at__gte=timezone.now() - timedelta(hours=24)).count(),
        "total_xp_awarded": HabitCompletion.objects.aggregate(t=Coalesce(Sum("xp_earned"), 0))["t"],
        "xp_mismatches": xp_mismatches.count(),
        "total_users": users.count(),
        "active_users": users.filter(is_active=True).count(),
        "inactive_users": users.filter(is_active=False).count(),
        "staff_users": users.filter(is_staff=True).count(),
        "new_this_week": users.filter(date_joined__gte=week_ago).count(),
        "level_count": Level.objects.count(),
        "level_mismatches": mismatched.count(),
        "recent_users": users.select_related("current_level").order_by("-date_joined")[:25],
    }
    return render(request, "dashboard/admin.html", context)


@member_required
@require_POST
def notifications_mark_read(request):
    """Mark the signed-in player's own level-up notifications as read, then return to the page they were on."""
    LevelUpNotification.objects.filter(user=request.user, read_at__isnull=True).update(read_at=timezone.now())
    return redirect_back(request, "user_dashboard")
