"""Tests for the redesigned interface: scrolling landing page, light/dark + colour picker, error pages."""
import re
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

User = get_user_model()
PW = "Str0ng-pass-123"


def css():
    return Path(settings.BASE_DIR, "static", "css", "style.css").read_text(encoding="utf-8")


class LandingPageTests(TestCase):
    def test_visitor_sees_every_scrolling_section_and_matching_nav_links(self):
        r = self.client.get(reverse("home"))
        self.assertEqual(r.status_code, 200)
        for section in ("top", "rules", "planner", "inside"):
            self.assertContains(r, f'id="{section}"')
            self.assertContains(r, f'#{section}"')            # nav link to that section
        for label in ("The game", "Plan your climb", "What&rsquo;s inside"):
            self.assertContains(r, label)

    def test_landing_does_not_reuse_the_wording_of_the_reference_site(self):
        text = self.client.get(reverse("home")).content.decode()
        for phrase in ("How it works", "Interactive timeline", "Everything you need", "Color combinations", "Solid colors in three steps"):
            self.assertNotIn(phrase, text)

    def test_landing_only_promises_features_that_exist(self):
        html = self.client.get(reverse("home")).content.decode()
        text = re.sub(r"<(script|style)\b.*?</\1>|<[^>]+>", " ", html, flags=re.S).lower()  # visible words only
        for word in ("badge", "reminder", "notification"):     # not built (or removed), so the page must not promise them
            self.assertNotIn(word, text)
        self.assertNotIn("leaderboard", text)  # social features are out of scope (SDD 1.5)

    def test_demo_and_timeline_markup_and_scripts_are_present(self):
        r = self.client.get(reverse("home"))
        self.assertContains(r, 'id="board"')
        self.assertContains(r, 'id="stairs"')
        self.assertContains(r, 'id="streak-rule"')
        self.assertContains(r, "js/landing.js")
        self.assertContains(r, "js/theme.js")

    def test_logged_in_user_is_sent_to_the_dashboard_not_the_landing_page(self):
        user = User.objects.create_user(email="p@example.com", password=PW, display_name="P")
        self.client.force_login(user)
        self.assertRedirects(self.client.get(reverse("home")), reverse("dashboard"), fetch_redirect_response=False)


class ThemePickerTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="p@example.com", password=PW, display_name="P")

    def test_picker_has_light_dark_and_ten_solid_colors_only(self):
        html = self.client.get(reverse("home")).content.decode()
        self.assertIn('data-mode="light"', html)
        self.assertIn('data-mode="dark"', html)
        self.assertEqual(len(re.findall(r'class="swatch" data-accent="', html)), 10)
        self.assertNotIn("data-combo", html)           # no colour combinations
        self.assertNotIn("combination", html.lower())

    def test_every_picker_option_has_a_matching_css_rule(self):
        html = self.client.get(reverse("home")).content.decode()
        stylesheet = css()
        accents = re.findall(r'class="swatch" data-accent="([a-z]+)"', html)
        self.assertEqual(len(accents), 10)
        for name in accents:
            self.assertIn(f'[data-accent="{name}"]', stylesheet)
        self.assertNotIn("data-combo", stylesheet)
        self.assertIn(':root[data-theme="dark"]', stylesheet)

    def test_picker_and_early_theme_script_appear_on_public_and_app_pages(self):
        pages = [self.client.get(reverse("login")), self.client.get(reverse("register")),
                 self.client.get("/definitely/not/a/page/")]
        self.client.force_login(self.user)
        pages += [self.client.get(reverse("user_dashboard")), self.client.get(reverse("habit_list")),
                  self.client.get(reverse("profile"))]
        for r in pages:
            self.assertContains(r, 'id="theme-toggle"', status_code=r.status_code)
            self.assertContains(r, "lul-theme", status_code=r.status_code)  # saved theme applied before paint

    def test_theme_script_is_served(self):
        r = self.client.get("/static/js/theme.js")
        self.assertEqual(r.status_code, 200)
        self.assertIn(b"localStorage", b"".join(r.streaming_content))

    def test_css_defines_light_and_dark_text_colours_with_the_accent_variables(self):
        stylesheet = css()
        self.assertIn("--accent:", stylesheet)
        self.assertNotIn("--accent-2", stylesheet)
        self.assertRegex(stylesheet, r"\.btn \{[^}]*var\(--grad\)")


class ErrorPageStyleTests(TestCase):
    def test_server_error_page_is_stand_alone_but_follows_the_saved_theme(self):
        html = Path(settings.BASE_DIR, "templates", "500.html").read_text(encoding="utf-8")
        self.assertIn("lul-theme", html)
        self.assertNotIn("{%", html)  # no template tags: it must render even when the app is broken


class MotionTests(TestCase):
    def test_stylesheet_has_hover_entrance_and_page_transition_motion(self):
        stylesheet = css()
        for needle in ("@keyframes rise", "@keyframes page-in", ".btn:hover", ".habit-row:hover", "@view-transition",
                       "theme-fade"):
            self.assertIn(needle, stylesheet)

    def test_motion_respects_reduced_motion_preference(self):
        stylesheet = css()
        self.assertIn("@media (prefers-reduced-motion: reduce)", stylesheet)
        self.assertIn("animation: none !important", stylesheet)
        # page transitions are only switched on for people who have not asked for less motion
        self.assertRegex(stylesheet, r"@media \(prefers-reduced-motion: no-preference\) \{\s*@view-transition")

    def test_hidden_until_scrolled_content_only_hides_when_scripts_run(self):
        self.assertIn(".js .reveal:not(.in)", css())
        html = self.client.get(reverse("home")).content.decode()
        self.assertIn('classList.add("js")', html)


class NavigationTests(TestCase):
    def test_players_get_the_small_bell_but_no_notifications_link_or_page(self):
        user = User.objects.create_user(email="p@example.com", password=PW, display_name="P")
        self.client.force_login(user)
        html = self.client.get(reverse("habit_list")).content.decode()
        self.assertIn('id="bell-toggle"', html)
        self.assertNotIn('href="/notifications/"', html)
        self.assertLess(html.index('id="bell-toggle"'), html.index("Log out"))   # the bell sits left of Log out

    def test_every_nav_section_key_has_a_matching_section_on_the_page(self):
        """Regression: an old script looked for section ids that no longer existed, so the highlight never moved."""
        html = self.client.get(reverse("home")).content.decode()
        keys = re.findall(r'data-spy="([a-z]+)"', html)
        self.assertEqual(keys, ["top", "rules", "planner", "inside"])
        for key in keys:
            self.assertIn(f'id="{key}"', html)

    def test_scroll_highlight_script_tracks_scrolling_and_marks_the_current_link(self):
        script = Path(settings.BASE_DIR, "static", "js", "landing.js").read_text(encoding="utf-8")
        for needle in ('addEventListener("scroll"', "aria-current", 'classList.toggle("is-active"', "scrollHeight"):
            self.assertIn(needle, script)


class GlassTests(TestCase):
    def test_glass_panes_have_light_and_dark_values_and_a_fallback(self):
        stylesheet = css()
        for token in ("--glass-bg", "--glass-sheen", "--glass-rim", "--glass-pop", "--glow-a"):
            self.assertGreaterEqual(stylesheet.count(token + ":"), 2, token)      # defined for light and for dark
        self.assertIn("backdrop-filter: blur(14px)", stylesheet)
        self.assertIn("@supports not", stylesheet)                                 # solid surfaces where blur is missing
        self.assertIn("prefers-reduced-transparency", stylesheet)

    def test_cards_and_panels_use_the_glass_tokens(self):
        stylesheet = css()
        self.assertRegex(stylesheet, r"\.card \{[^}]*var\(--glass-bg\)")
        self.assertRegex(stylesheet, r"\.theme-panel \{[^}]*var\(--glass-pop\)")
        self.assertRegex(stylesheet, r"\.bell-panel \{[^}]*var\(--glass-pop\)")
        self.assertIn("body::before", stylesheet)                                  # the accent glow behind the glass

    def test_fading_grid_backdrop_supports_light_and_dark_themes(self):
        stylesheet = css()
        self.assertGreaterEqual(stylesheet.count("--grid-line:"), 2)
        self.assertIn("body::after", stylesheet)
        self.assertIn("mask-image:", stylesheet)
        self.assertIn(".topbar::after", stylesheet)
