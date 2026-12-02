from django import forms
from django.contrib.auth import get_user_model
from django.db import transaction

from .models import MAX_TAGS_PER_HABIT, XP_BY_DIFFICULTY, Difficulty, Habit, Tag
from .services import HabitError, check_can_add_active_habit


class HabitForm(forms.ModelForm):
    tags = forms.CharField(
        required=False,
        label="Tags",
        help_text=f"Up to {MAX_TAGS_PER_HABIT} tags, separated by commas (for example: health, study).",
    )

    class Meta:
        model = Habit
        fields = ("title", "description", "frequency", "difficulty", "reminder_time")
        labels = {"reminder_time": "Reminder time (optional)"}
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
            "frequency": forms.RadioSelect(attrs={"class": "choice-cards"}),
            "difficulty": forms.RadioSelect(attrs={"class": "choice-cards"}),
            "reminder_time": forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
        }

    def __init__(self, *args, user, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)
        self.fields["title"].help_text = "1 to 100 characters."
        self.fields["reminder_time"].help_text = "Reminder delivery is not available yet; the time is saved for when it is."
        self.fields["difficulty"].choices = [(v, f"{label} · {XP_BY_DIFFICULTY[v]} XP") for v, label in Difficulty.choices]
        self.fields["difficulty"].help_text = "Harder habits earn more XP every time you complete them."
        if self.instance.pk:
            self.initial["tags"] = ", ".join(t.name for t in self.instance.tags.all())
            if self.instance.completions.exists():
                # Changing daily/weekly after history exists would corrupt the habit's periods and streak.
                self.fields["frequency"].disabled = True
                self.fields["frequency"].help_text = "Locked because this habit already has completion history."

    def clean_title(self):
        title = self.cleaned_data["title"].strip()
        if not title:
            raise forms.ValidationError("Title is required.")
        clash = Habit.objects.filter(user=self.user, title__iexact=title).exclude(pk=self.instance.pk)
        if clash.exists():  # BR-09
            raise forms.ValidationError("You already have a habit with this title.")
        return title

    def clean_description(self):
        description = (self.cleaned_data.get("description") or "").strip()
        return description or None

    def clean_tags(self):
        names, seen = [], set()
        for raw in self.cleaned_data.get("tags", "").split(","):
            name = raw.strip()
            if not name or name.lower() in seen:
                continue
            if len(name) > 30:
                raise forms.ValidationError("Each tag must be 1 to 30 characters long.")
            seen.add(name.lower())
            names.append(name)
        if len(names) > MAX_TAGS_PER_HABIT:  # BR-10
            raise forms.ValidationError(f"A habit can have at most {MAX_TAGS_PER_HABIT} tags.")
        return names

    def clean(self):
        cleaned = super().clean()
        if not self.instance.pk:
            try:
                check_can_add_active_habit(self.user)  # BR-08
            except HabitError as exc:
                raise forms.ValidationError(str(exc))
        elif cleaned.get("reminder_time") and not self.instance.is_active:  # BR-13
            self.add_error("reminder_time", "Activate this habit before setting a reminder time.")
        return cleaned

    def save(self, commit=True):
        habit = super().save(commit=False)
        habit.user = self.user
        if commit:
            User = get_user_model()
            is_new = habit.pk is None
            with transaction.atomic():
                User.objects.select_for_update().get(pk=self.user.pk)
                if is_new:
                    check_can_add_active_habit(self.user)  # BR-08 enforced under lock
                habit.save()
                tags = []
                for name in self.cleaned_data["tags"]:
                    tag = Tag.objects.filter(user=self.user, name__iexact=name).first()
                    if tag is None:
                        tag = Tag.objects.create(user=self.user, name=name)
                    tags.append(tag)
                habit.tags.set(tags)
        return habit
