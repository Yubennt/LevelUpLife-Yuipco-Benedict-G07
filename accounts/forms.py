from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

from .validators import time_zone_names

User = get_user_model()


class RegisterForm(UserCreationForm):
    """Register with email + password. New accounts are always regular users (is_staff = False)."""

    class Meta:
        model = User
        fields = ("email", "display_name")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["email"].required = True
        self.fields["display_name"].required = True
        self.fields["display_name"].help_text = "The name shown in the app (max 50 characters)."
        self.fields["password2"].label = "Confirm password"
        self.fields["password2"].help_text = "Enter the same password again."

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists.")  # BR-01
        return email

    def clean_display_name(self):
        name = (self.cleaned_data.get("display_name") or "").strip()
        if not name:
            raise forms.ValidationError("Display name is required.")
        return name


class LoginForm(AuthenticationForm):
    # The field keeps the name "username" because Django and django-axes both look for it.
    username = forms.CharField(label="Email", widget=forms.EmailInput(attrs={"autofocus": True, "autocomplete": "email"}))
    # "Log in as": Player or Admin. The choice is checked on the server against is_staff (BR-04), so it is not just
    # cosmetic. If the field is not sent at all, the account is simply signed in by its own role (older clients/tests).
    role = forms.ChoiceField(
        label="Log in as", required=False, initial="player",
        choices=[("player", "Player"), ("admin", "Admin")], widget=forms.RadioSelect,
    )
    error_messages = {
        "invalid_login": "Incorrect email or password. Please try again.",
        "inactive": "This account is deactivated.",
        "not_admin": "This account is not an administrator. Choose Player to log in.",
        "admin_only": "This is an administrator account. Choose Admin to log in.",
    }

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)  # keeps the "deactivated account" check (BR-05)
        role = self.cleaned_data.get("role")
        if role == "admin" and not user.is_staff:
            raise forms.ValidationError(self.error_messages["not_admin"], code="not_admin")
        if role == "player" and user.is_staff:
            raise forms.ValidationError(self.error_messages["admin_only"], code="admin_only")


class ProfileForm(forms.ModelForm):
    """F-02: display name, personal goal, time zone and reminder preference."""

    time_zone = forms.ChoiceField(choices=lambda: [(z, z) for z in time_zone_names()])

    class Meta:
        model = User
        fields = ("display_name", "personal_goal", "time_zone", "reminders_enabled")
        labels = {"reminders_enabled": "Send me habit reminders", "personal_goal": "Personal goal"}
        widgets = {"personal_goal": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["display_name"].required = True
        self.fields["time_zone"].help_text = "Decides when your day and week start for habits and reminders."
        self.fields["personal_goal"].help_text = "What are you levelling up for?"

    def clean_display_name(self):
        name = (self.cleaned_data.get("display_name") or "").strip()
        if not name:
            raise forms.ValidationError("Display name is required.")
        return name

    def clean_personal_goal(self):
        goal = (self.cleaned_data.get("personal_goal") or "").strip()
        return goal or None
