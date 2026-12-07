"""The {% asset %} tag: changed CSS/JS gets a new address so browsers never show an old stylesheet with a new page."""
import re
from unittest import mock

from django.template import Context, Template
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse


def render(source):
    return Template("{% load assets %}" + source).render(Context())


class AssetTagTests(SimpleTestCase):
    def test_adds_a_version_that_changes_when_the_file_changes(self):
        with mock.patch("dashboard.templatetags.assets.os.path.getmtime", return_value=1000):
            first = render("{% asset 'css/style.css' %}")
        with mock.patch("dashboard.templatetags.assets.os.path.getmtime", return_value=2000):
            second = render("{% asset 'css/style.css' %}")
        self.assertIn("/static/css/style.css?v=1000", first)
        self.assertIn("/static/css/style.css?v=2000", second)
        self.assertNotEqual(first, second)

    def test_unknown_file_falls_back_to_the_plain_address(self):
        self.assertEqual(render("{% asset 'css/does-not-exist.css' %}"), "/static/css/does-not-exist.css")

    def test_already_hashed_addresses_are_left_alone(self):
        with mock.patch("dashboard.templatetags.assets.static", return_value="/static/css/style.0123456789ab.css"):
            self.assertEqual(render("{% asset 'css/style.css' %}"), "/static/css/style.0123456789ab.css")


class AssetsInPagesTests(TestCase):
    def test_pages_link_versioned_css_and_scripts_that_the_server_still_serves(self):
        html = self.client.get(reverse("home")).content.decode()
        links = re.findall(r'(?:href|src)="(/static/(?:css|js)/[^"]+\?v=\d+)"', html)
        self.assertGreaterEqual(len(links), 3)             # style.css, theme.js, landing.js
        for link in links:
            r = self.client.get(link)
            self.assertEqual(r.status_code, 200, link)
