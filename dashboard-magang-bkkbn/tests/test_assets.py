"""Pemeriksaan ringan berkas aset: kurung kurawal CSS seimbang dan kait peta tersedia."""

from pathlib import Path

import pytest

ASSETS = Path("assets")


def balanced(text):
    depth = 0
    for char in text:
        depth += char == "{"
        depth -= char == "}"
        if depth < 0:
            return False
    return depth == 0


@pytest.mark.parametrize("name", ["style.css", "map.css"])
def test_css_braces_are_balanced(name):
    assert balanced((ASSETS / name).read_text(encoding="utf-8")), name


def test_map_component_exposes_views_and_modes():
    html = (ASSETS / "map.html").read_text(encoding="utf-8")
    for hook in ('data-view="2d"', 'data-view="3d"', 'data-mode="kelas"', 'data-mode="heat"'):
        assert hook in html, hook
    script = (ASSETS / "map.js").read_text(encoding="utf-8")
    assert "export default" in script and "setTriggerValue" in script


def test_style_uses_motion_safe_fallback():
    css = (ASSETS / "style.css").read_text(encoding="utf-8")
    assert "prefers-reduced-motion" in css
