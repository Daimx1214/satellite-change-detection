"""Theme system tests: 4 complete themes (NASA default), contrast, picker."""
import os

import pytest

import ui_common as ui

ROOT = os.path.join(os.path.dirname(__file__), "..")


def _lum(hex_color):
    h = hex_color.lstrip("#")
    rgb = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    rgb = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]


def _contrast(a, b):
    la, lb = _lum(a), _lum(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def test_four_themes_default_nasa():
    assert set(ui.THEMES) == {"nasa", "dark", "blue", "purple"}
    assert ui.DEFAULT_THEME == "nasa"
    # authentic NASA palette
    nasa = ui.THEMES["nasa"]
    assert nasa["primary"] == "#0B3D91"      # NASA Blue
    assert nasa["accent2"] == "#FC3D21"      # NASA Red (accent only)
    assert nasa["sidebar"] == "#000814"      # deep space
    assert nasa["sidebar2"] == "#061A40"
    assert nasa["bg"] == "#F6F7F9"
    assert nasa["surface"] == "#FFFFFF"
    assert ui.THEMES["dark"]["bg"] == "#0B0F14"
    assert ui.THEMES["dark"]["primary"] == "#22C55E"
    assert ui.THEMES["blue"]["primary"] == "#2563EB"
    assert ui.THEMES["purple"]["primary"] == "#7C3AED"


def test_theme_keys_consistent():
    key_sets = [set(t) for t in ui.THEMES.values()]
    assert all(ks == key_sets[0] for ks in key_sets)


@pytest.mark.parametrize("key", ["nasa", "dark", "blue", "purple"])
def test_theme_contrast_readable(key):
    t = ui.THEMES[key]
    assert _contrast(t["text"], t["bg"]) >= 7
    assert _contrast(t["text"], t["surface"]) >= 7
    assert _contrast(t["secondary"], t["bg"]) >= 4.5
    assert _contrast(t["primary_text"], t["primary"]) >= 4.5
    assert _contrast(t["sidebar_text"], t["sidebar"]) >= 7
    assert _contrast(t["explain_text"], t["explain_bg"]) >= 7
    assert _contrast(t["hero_text"], t["hero1"]) >= 7


def test_palette_syncs_to_selected_theme():
    for key, theme in ui.THEMES.items():
        pal = ui.get_palette({"scd_theme": key})
        assert pal["bg"] == theme["bg"] and pal["primary"] == theme["primary"]
    # invalid key falls back to default NASA theme
    assert ui.get_palette({"scd_theme": "nope"})["bg"] == ui.THEMES["nasa"]["bg"]
    ui.get_palette({"scd_theme": "nasa"})


@pytest.mark.parametrize("key", ["nasa", "dark", "blue", "purple"])
def test_home_renders_in_each_theme(key):
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(os.path.join(ROOT, "app.py"), default_timeout=90)
    at.session_state["scd_theme"] = key
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    labels = [b.label for b in at.button]
    assert any("NASA" in x for x in labels)
    assert any("Dark Premium" in x for x in labels)
    assert any("Blue Professional" in x for x in labels)
    assert any("Purple Gradient" in x for x in labels)
