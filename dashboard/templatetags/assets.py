"""Template tag that stops browsers from showing out-of-date CSS and JavaScript."""
import os
import re
from functools import lru_cache

from django import template
from django.contrib.staticfiles import finders
from django.templatetags.static import static

register = template.Library()
_HASHED = re.compile(r"\.[0-9a-f]{12}\.")


@lru_cache(maxsize=64)
def _source_file(path):
    return finders.find(path)


@register.simple_tag
def asset(path):
    """Like {% static %}, plus ?v=<time the file last changed>.

    When a file changes, its address changes too, so the browser fetches the new version instead of reusing an
    old cached copy (which would show a new page with an old stylesheet). On Render the files already carry a
    content hash in their name, so those addresses are returned unchanged.
    """
    url = static(path)
    if "?" in url or _HASHED.search(url):
        return url
    found = _source_file(path)
    if found:
        try:
            return f"{url}?v={int(os.path.getmtime(found))}"
        except OSError:
            pass
    return url
