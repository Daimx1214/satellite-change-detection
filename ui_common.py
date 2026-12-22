"""Shared Streamlit helpers: palette (Ch.7), session state, guards, invalidation,
one-click sample study areas, and a headless full-pipeline runner.

Session-state contract (identical for real uploads and sample areas):
  inputs   {"t1": entry, "t2": entry, "mapping": {band: 1-based index},
            "boa_offset": int, "overlap": float|None, "warnings": [str],
            "sample": {...} (only for bundled sample areas)}
  entry    {"path", "name", "sha256", "date" (datetime.date), "sensor",
            "meta" (core.open_metadata dict), "profile" (rasterio profile),
            optional "mask_path", "gt_path", "boa_offset", "product_id",
            "tile", "cloud_percent"}
  sensor   str, one of SENSORS
  preprocess / aligned / registration / enhance / detection / analysis /
  statistics / evaluation / report_pdf   (produced by pages 2-9)
  done     {step name: True};  params / meta / notice / temp_dir
"""
import datetime
import json
import logging
import os
import shutil
import tempfile
import traceback
from pathlib import Path

import numpy as np
import streamlit as st

import core

log = logging.getLogger("satellite_change_detection")
if not log.handlers:
    _h = logging.StreamHandler(); _h.setFormatter(logging.Formatter("%(levelname)s %(message)s"))
    log.addHandler(_h); log.setLevel(logging.INFO)

ROOT = Path(__file__).resolve().parent
SAMPLE_ROOT = ROOT / "data" / "sample"

# Theme system (user verdicts 2026-12-21/22: change all the colours
# properly, then a colour combination like NASA websites).
# Four complete themes, applied to EVERYTHING via CSS below + the
# dynamic PALETTE dict (pages read ui.PALETTE[...] for Plotly colours,
# so charts follow the theme too). Default is the NASA theme:
# authentic NASA Blue #0B3D91 + NASA Red #FC3D21 (accent only) on deep
# space navy #000814/#061A40, white cards, light grey #F6F7F9 page —
# the nasa.gov look. Okabe-Ito class colours are unchanged for maps.
THEMES = {
 "nasa": {
  "label": "🚀 NASA", "base": "light",
  "bg": "#F6F7F9", "surface": "#FFFFFF", "elevated": "#EAF0FA",
  "border": "#C9D4E8", "text": "#1B1B1B", "secondary": "#3D4551",
  "heading": "#000814", "primary": "#0B3D91", "primary_hover": "#082E6E",
  "primary_text": "#FFFFFF", "accent2": "#FC3D21", "success": "#007A33",
  "warning": "#B45309", "error": "#B42318", "navy": "#0B3D91",
  "sidebar": "#000814", "sidebar2": "#061A40", "sidebar_text": "#FFFFFF",
  "sidebar_muted": "#B9C9E8", "hero1": "#000814", "hero2": "#061A40",
  "hero3": "#0B3D91", "hero_text": "#FFFFFF",
  "explain_bg": "#EAF0FA", "explain_border": "#0B3D91", "explain_text": "#061A40",
  "ready_bg": "#E6F4EA", "ready_text": "#14532D", "ready_border": "#34A853",
  "blocked_bg": "#FDECEA", "blocked_text": "#7F1D1D", "blocked_border": "#FC3D21",
  "step_done": "#7FB3FF", "step_todo": "#AFC2E0", "progress": "#FC3D21",
  "disabled_bg": "#E4E7EC", "disabled_text": "#5B6472", "disabled_border": "#C9D4E8",
  "shadow": "rgba(11,61,145,0.16)", "input_bg": "#FFFFFF",
 },
 "dark": {
  "label": "⚫ Dark Premium", "base": "dark",
  "bg": "#0B0F14", "surface": "#151D27", "elevated": "#1C2836",
  "border": "#2E4156", "text": "#F8FAFC", "secondary": "#B6C6D6",
  "heading": "#FFFFFF", "primary": "#22C55E", "primary_hover": "#4ADE80",
  "primary_text": "#04150A", "accent2": "#38BDF8", "success": "#4ADE80",
  "warning": "#FBBF24", "error": "#F87171", "navy": "#0F172A",
  "sidebar": "#0F172A", "sidebar2": "#052E22", "sidebar_text": "#FFFFFF",
  "sidebar_muted": "#A7C4B5", "hero1": "#052E22", "hero2": "#065F46",
  "hero3": "#22C55E", "hero_text": "#ECFDF5",
  "explain_bg": "#102A1E", "explain_border": "#22C55E", "explain_text": "#E7FFF0",
  "ready_bg": "#14532D", "ready_text": "#DCFCE7", "ready_border": "#22C55E",
  "blocked_bg": "#450A0A", "blocked_text": "#FEE2E2", "blocked_border": "#F87171",
  "step_done": "#4ADE80", "step_todo": "#9FB3C8", "progress": "#22C55E",
  "disabled_bg": "#1C2836", "disabled_text": "#7C8DA0", "disabled_border": "#2E4156",
  "shadow": "rgba(0,0,0,0.45)", "input_bg": "#0F172A",
 },
 "blue": {
  "label": "🔵 Blue Professional", "base": "light",
  "bg": "#EEF5FF", "surface": "#FFFFFF", "elevated": "#DBEAFE",
  "border": "#B9D2F5", "text": "#0F2A52", "secondary": "#43597A",
  "heading": "#0B2A5B", "primary": "#2563EB", "primary_hover": "#1D4ED8",
  "primary_text": "#FFFFFF", "accent2": "#0891B2", "success": "#15803D",
  "warning": "#B45309", "error": "#DC2626", "navy": "#0B2A5B",
  "sidebar": "#0B2A5B", "sidebar2": "#123E7C", "sidebar_text": "#FFFFFF",
  "sidebar_muted": "#B9D2F5", "hero1": "#0B2A5B", "hero2": "#1D4ED8",
  "hero3": "#38BDF8", "hero_text": "#EFF6FF",
  "explain_bg": "#DBEAFE", "explain_border": "#2563EB", "explain_text": "#0F2A52",
  "ready_bg": "#DCFCE7", "ready_text": "#14532D", "ready_border": "#86EFAC",
  "blocked_bg": "#FEE2E2", "blocked_text": "#7F1D1D", "blocked_border": "#FCA5A5",
  "step_done": "#7DD3FC", "step_todo": "#C7D6EA", "progress": "#38BDF8",
  "disabled_bg": "#E2E8F0", "disabled_text": "#64748B", "disabled_border": "#CBD5E1",
  "shadow": "rgba(11,42,91,0.14)", "input_bg": "#FFFFFF",
 },
 "purple": {
  "label": "🟣 Purple Gradient", "base": "light",
  "bg": "#F3EFFF", "surface": "#FFFFFF", "elevated": "#E9E2FF",
  "border": "#D3C2FF", "text": "#2E1065", "secondary": "#55447F",
  "heading": "#2E1065", "primary": "#7C3AED", "primary_hover": "#6D28D9",
  "primary_text": "#FFFFFF", "accent2": "#DB2777", "success": "#15803D",
  "warning": "#B45309", "error": "#DC2626", "navy": "#2E1065",
  "sidebar": "#2E1065", "sidebar2": "#6D28D9", "sidebar_text": "#FFFFFF",
  "sidebar_muted": "#D8CCFF", "hero1": "#2E1065", "hero2": "#7C3AED",
  "hero3": "#DB2777", "hero_text": "#F5F3FF",
  "explain_bg": "#EDE9FE", "explain_border": "#7C3AED", "explain_text": "#2E1065",
  "ready_bg": "#DCFCE7", "ready_text": "#14532D", "ready_border": "#86EFAC",
  "blocked_bg": "#FEE2E2", "blocked_text": "#7F1D1D", "blocked_border": "#FCA5A5",
  "step_done": "#F0ABFC", "step_todo": "#D8CCFF", "progress": "#E879F9",
  "disabled_bg": "#E9E2FF", "disabled_text": "#7C6FA6", "disabled_border": "#D3C2FF",
  "shadow": "rgba(46,16,101,0.16)", "input_bg": "#FFFFFF",
 },
}
DEFAULT_THEME = "nasa"
# Dynamic palette: mutated in place by get_palette() so every existing
# ui.PALETTE[...] lookup (Plotly colours in pages) follows the theme.
PALETTE = dict(THEMES[DEFAULT_THEME])

def current_theme_key(state=None):
    ss = st.session_state if state is None else state
    key = ss.get("scd_theme", DEFAULT_THEME)
    return key if key in THEMES else DEFAULT_THEME

def get_palette(state=None):
    """Sync PALETTE to the selected theme and return it."""
    theme = THEMES[current_theme_key(state)]
    PALETTE.clear(); PALETTE.update(theme)
    return PALETTE

def set_theme(key):
    """Request a theme change (applied before widgets on next rerun)."""
    if key in THEMES:
        st.session_state["_pending_theme"] = key

def theme_picker():
    """Visible colour-theme picker (sidebar). Choice persists in session."""
    st.markdown("**🎨 Colour theme**")
    st.caption("Change the app colours here — keep the theme you like best.")
    st.selectbox("Choose a colour theme", list(THEMES.keys()),
                 format_func=lambda k: THEMES[k]["label"],
                 key="scd_theme", label_visibility="collapsed")
    get_palette()

def theme_buttons():
    """Big theme buttons for the Home hero area."""
    st.markdown("**🎨 Choose the app colour theme:**")
    cols = st.columns(len(THEMES))
    current = current_theme_key()
    for col, (key, theme) in zip(cols, THEMES.items()):
        with col:
            label = theme["label"] + (" ✓" if key == current else "")
            if st.button(label, width="stretch", key=f"theme_btn_{key}",
                         type="primary" if key == current else "secondary"):
                set_theme(key); st.rerun()
CLASS_COLORS = core.CLASS_COLORS
CLASS_NAMES = core.CLASS_NAMES
STEPS = ["Upload", "Preprocess", "Register", "Enhance", "Detect Change",
         "Analysis", "Statistics", "Viewer", "Report"]
STEP_PAGES = {"Upload": "pages/1_Upload.py", "Preprocess": "pages/2_Preprocess.py",
              "Register": "pages/3_Register.py", "Enhance": "pages/4_Enhance.py",
              "Detect Change": "pages/5_Detect_Change.py",
              "Analysis": "pages/6_Analysis.py", "Statistics": "pages/7_Statistics.py",
              "Viewer": "pages/8_Viewer.py", "Report": "pages/9_Report.py"}
# Plain-language display names (internal step keys above stay unchanged).
STEP_LABELS = {"Upload": "1 · Upload Images", "Preprocess": "2 · Clean Images",
               "Register": "3 · Align Images", "Enhance": "4 · Enhance Photos",
               "Detect Change": "5 · Find Changes",
               "Analysis": "6 · Analysis — Vegetation / Built-up / Water",
               "Statistics": "7 · Results", "Viewer": "8 · Map Viewer",
               "Report": "9 · PDF Report"}
STEP_HELP = {
 "Upload": ("Here you provide two satellite images — an earlier one (T1) and a later one (T2), "
            "both of the same place.", "Press a sample area button below, or upload your own two images."),
 "Preprocess": ("The images are cleaned — cloud, shadow and faulty pixels are removed "
                "so that the comparison is accurate.",
                "Just press the 'Clean the images' button. You do not need to change any settings."),
 "Register": ("The two images are aligned exactly on top of each other, so that every "
              "pixel shows the same place.", "Press 'Align the images', then check the result and continue."),
 "Enhance": ("The images are made clearer and brighter for viewing only. "
             "This does not change the result numbers.", "Choose a setting you like, or go straight to the next step."),
 "Detect Change": ("The app compares every pixel of the two images and creates a change map — "
                   "where the built-up area grew, and where water or vegetation changed.",
                   "Press the 'Find changes' button and the map will appear below."),
 "Analysis": ("The change is explained in three parts: vegetation, "
              "built-up area (urban) and water.",
              "View the three tabs above, one by one."),
 "Statistics": ("All the numbers are here — what percentage changed, how many hectares, "
                "and which type of change is the largest.", "Read the large numbers, then view the map in the Map Viewer."),
 "Viewer": ("Open the large map and zoom in, compare the earlier and later images with the slider, "
            "and place the coloured change map on top.", "Move the slider and see what has changed."),
 "Report": ("The full report is created as one PDF file — maps, numbers, everything. "
            "Ready to give to your teacher.", "Press 'Create the PDF report', then download it."),
}
CLASS_PLAIN = {1: "Vegetation increased", 2: "Vegetation decreased",
               3: "Built-up area increased", 4: "Water increased",
               5: "Water decreased", 6: "Other change"}
SAMPLE_PLAIN = {
 "dubai_urban": ("Dubai — Urban growth",
                 "How much new buildings, roads and coastal construction there was in Dubai, from 2019 to 2024."),
 "lake_mead_water": ("Lake Mead (USA) — Water loss",
                     "How much water this large lake lost from 2019 to 2022, and how far its shores retreated."),
 "rondonia_vegetation": ("Rondônia (Brazil) — Forest loss",
                         "How much forest was cleared near the Amazon from 2019 to 2024, and how much vegetation was lost."),
 "sindh_flood": ("Sindh (Dadu / Manchar Lake) — 2022 floods",
                 "How much land went under water in the 2022 floods, compared with 2021."),
}
SENSORS = ["Sentinel-2 L2A", "Landsat 8-9 C2 L2", "Generic RGB"]
BAND_NAMES = ["blue", "green", "red", "nir", "swir1"]
RGB_NAMES = ["red", "green", "blue"]
SENSOR_BAND_LABELS = {
    "Sentinel-2 L2A": {"blue": "B02", "green": "B03", "red": "B04", "nir": "B08", "swir1": "B11"},
    "Landsat 8-9 C2 L2": {"blue": "SR_B2", "green": "SR_B3", "red": "SR_B4", "nir": "SR_B5", "swir1": "SR_B6"},
    "Generic RGB": {"red": "R", "green": "G", "blue": "B"},
}
DEFAULT_PARAMS = {
    "overlap_requirement": 60, "masked_warning": 30, "median_kernel": 3,
    "gaussian_sigma": 1.0, "mask_snow": True, "percentile_low": 2, "percentile_high": 98,
    "orb_features": 5000, "match_ratio": 0.75, "ransac_thr": 3.0,
    "accept_inliers": 30, "accept_rmse": 1.5,
    "clahe_clip": 2.0, "clahe_tiles": 8, "gamma": 1.0, "brightness": 0, "contrast": 1.0,
    "threshold_method": "otsu", "k": 2.0, "morph_kernel": 3, "min_object": 5,
    "veg_thr": 0.3, "d_ndvi": 0.2, "water_thr": 0.0, "ndbi_thr": 0.0, "ndvi_cap": 0.2,
    "overlay_opacity": 70,
}

def inject_css():
    p = get_palette()
    nasa_css = ""
    if current_theme_key() == "nasa":
        # nasa.gov look: deep-space starfield hero + NASA red stripe,
        # red only as accent (stripe, underlines, progress, nav edge).
        nasa_css = """
    .scd-hero { position: relative; overflow: hidden;
              background:
                radial-gradient(1.5px 1.5px at 12% 28%, rgba(255,255,255,0.95) 50%, transparent 51%),
                radial-gradient(1px 1px at 32% 72%, rgba(255,255,255,0.8) 50%, transparent 51%),
                radial-gradient(1.5px 1.5px at 55% 18%, rgba(255,255,255,0.9) 50%, transparent 51%),
                radial-gradient(1px 1px at 71% 58%, rgba(255,255,255,0.75) 50%, transparent 51%),
                radial-gradient(2px 2px at 86% 30%, rgba(255,255,255,0.95) 50%, transparent 51%),
                radial-gradient(1px 1px at 93% 78%, rgba(255,255,255,0.8) 50%, transparent 51%),
                radial-gradient(1px 1px at 44% 44%, rgba(255,255,255,0.65) 50%, transparent 51%),
                radial-gradient(1.5px 1.5px at 64% 86%, rgba(255,255,255,0.85) 50%, transparent 51%),
                linear-gradient(115deg, #000814 0%, #061A40 55%, #0B3D91 125%); }
    .scd-hero::after { content: ""; position: absolute; left: 0; right: 0; bottom: 0;
              height: 7px; background: #FC3D21; }
    section[data-testid="stSidebar"] { border-right: 4px solid #FC3D21; }
    section[data-testid="stSidebar"] a[data-testid="stSidebarNavLink"][aria-current="page"] {
              background: #0B3D91; border-left: 5px solid #FC3D21; }
    h2 { border-bottom: 3px solid #FC3D21; padding-bottom: 6px; }
    .scd-eyebrow { color: #FC3D21; }
    div[data-testid="stMetric"] { border-top: 5px solid #FC3D21; }
    .scd-how .num { background: #0B3D91; color: #FFFFFF;
              box-shadow: 0 0 0 3px #FFFFFF, 0 0 0 6px #FC3D21; }
    .scd-result-chip { background: #0B3D91; color: #FFFFFF; border-color: #0B3D91; }
    """
    st.markdown(f"""<style>
    html, body, [class*="css"] {{ font-family: "Segoe UI", Inter, system-ui, -apple-system, sans-serif; }}
    .stApp {{ background: {p['bg']}; color: {p['text']}; font-size: 17px; }}
    .block-container {{ padding-top: 1.6rem; padding-bottom: 3rem; max-width: 1320px; }}
    h1 {{ color: {p['heading']}; font-size: 2.3rem !important; font-weight: 800; letter-spacing: -0.02em; }}
    h2 {{ color: {p['heading']}; font-size: 1.55rem !important; font-weight: 750; margin-top: 1.4rem; }}
    h3 {{ color: {p['heading']}; font-size: 1.25rem !important; font-weight: 700; }}
    h4 {{ color: {p['heading']}; }}
    p, li, label, .stCaption {{ color: {p['text']}; }}
    [data-testid="stCaptionContainer"] {{ color: {p['secondary']} !important; font-size: 0.95rem; }}
    /* ---- sidebar: deep navy, white text ---- */
    section[data-testid="stSidebar"] {{ background: linear-gradient(180deg, {p['sidebar']} 0%, {p['sidebar2']} 100%);
              border-right: none; min-width: 290px; }}
    section[data-testid="stSidebar"] * {{ color: {p['sidebar_text']} !important; }}
    section[data-testid="stSidebar"] [data-testid="stCaptionContainer"] {{ color: {p['sidebar_muted']} !important; }}
    section[data-testid="stSidebar"] a[data-testid="stSidebarNavLink"] {{
              border-radius: 10px; padding: 9px 12px; margin: 2px 6px; font-size: 1.02rem; font-weight: 600; }}
    section[data-testid="stSidebar"] a[data-testid="stSidebarNavLink"]:hover {{ background: rgba(255,255,255,0.12); }}
    section[data-testid="stSidebar"] a[data-testid="stSidebarNavLink"][aria-current="page"] {{
              background: {p['primary']}; }}
    section[data-testid="stSidebar"] .stButton > button {{
              background: rgba(255,255,255,0.10); color: #FFFFFF !important;
              border: 1px solid rgba(255,255,255,0.45); }}
    section[data-testid="stSidebar"] [data-testid="stProgress"] > div > div {{
              background: rgba(255,255,255,0.25); }}
    section[data-testid="stSidebar"] [data-testid="stProgress"] > div > div > div {{
              background: {p['progress']}; }}
    /* ---- hero / cards / boxes ---- */
    .scd-hero {{ background: linear-gradient(120deg, {p['hero1']} 0%, {p['hero2']} 58%, {p['hero3']} 130%);
              border-radius: 22px; padding: 38px 40px; margin-bottom: 22px;
              box-shadow: 0 18px 42px {p['shadow']}; }}
    .scd-hero h1 {{ color: {p['hero_text']}; margin: 0 0 12px 0; font-size: 2.6rem !important; line-height: 1.08; }}
    .scd-hero p {{ color: {p['hero_text']}; font-size: 1.18rem; line-height: 1.55; margin: 0; max-width: 880px; }}
    .scd-eyebrow {{ color: {p['primary']}; font-size: 0.85rem; font-weight: 800;
              letter-spacing: 0.14em; text-transform: uppercase; margin-bottom: 4px; }}
    .scd-card {{ background: {p['surface']}; border: 1px solid {p['border']}; border-radius: 18px;
              padding: 20px 22px; margin: 10px 0; height: calc(100% - 20px);
              box-shadow: 0 8px 26px {p['shadow']}; }}
    .scd-card h4 {{ margin: 0 0 8px 0; font-size: 1.15rem; }}
    .scd-explain {{ background: {p['explain_bg']}; color: {p['explain_text']}; border: 1px solid {p['explain_border']}; border-left: 6px solid {p['primary']};
              border-radius: 14px; padding: 16px 20px; margin: 12px 0 20px 0; font-size: 1.05rem; line-height: 1.55; }}
    .scd-explain b {{ color: {p['explain_text']}; }}
    .scd-how {{ background: {p['surface']}; border: 1px solid {p['border']}; border-radius: 18px;
              padding: 22px; text-align: center; height: calc(100% - 16px); margin: 8px 0;
              box-shadow: 0 8px 26px {p['shadow']}; }}
    .scd-how .num {{ display: inline-flex; align-items: center; justify-content: center;
              width: 46px; height: 46px; border-radius: 50%; background: {p['primary']};
              color: {p['primary_text']}; font-size: 1.3rem; font-weight: 800; margin-bottom: 10px; }}
    .scd-how h4 {{ margin: 0 0 6px 0; font-size: 1.12rem; }}
    .scd-muted {{ color: {p['secondary']}; }}
    .scd-badge {{ display: inline-block; padding: 4px 13px; border-radius: 999px;
              font-weight: 700; font-size: 0.86rem; margin: 2px 4px 2px 0; }}
    .scd-ready {{ background: {p['ready_bg']}; color: {p['ready_text']}; border: 1px solid {p['ready_border']}; }}
    .scd-blocked {{ background: {p['blocked_bg']}; color: {p['blocked_text']}; border: 1px solid {p['blocked_border']}; }}
    .scd-chip {{ background: rgba(255,255,255,0.16); color: #FFFFFF; border: 1px solid rgba(255,255,255,0.4); }}
    .scd-result-chip {{ background: {p['explain_bg']}; color: {p['explain_text']}; border: 1px solid {p['explain_border']};
              display: inline-block; padding: 5px 14px; border-radius: 999px; font-weight: 800; margin: 6px 0; }}
    .scd-step {{ padding: 6px 12px; border-radius: 9px; margin: 3px 0; display: block; font-size: 1rem; }}
    .scd-step-done {{ color: {p['step_done']} !important; font-weight: 650; }}
    .scd-step-todo {{ color: {p['step_todo']} !important; }}
    .scd-step-current {{ background: rgba(255,255,255,0.16); color: #FFFFFF !important;
              font-weight: 800; border-left: 4px solid {p['progress']}; }}
    .scd-empty {{ background: {p['surface']}; border: 2px dashed {p['explain_border']}; border-radius: 18px;
              padding: 28px 30px; margin: 16px 0; box-shadow: 0 8px 26px {p['shadow']}; }}
    .scd-empty h4 {{ margin: 0 0 8px 0; font-size: 1.3rem; }}
    .scd-empty p {{ font-size: 1.05rem; line-height: 1.55; }}
    .scd-sample-meta {{ color: {p['secondary']}; font-size: 0.98rem; line-height: 1.55; }}
    .scd-legend {{ display: flex; flex-wrap: wrap; gap: 8px; margin: 10px 0; }}
    .scd-legend span {{ background: {p['surface']}; border: 1px solid {p['border']}; border-radius: 999px;
              padding: 6px 14px; font-size: 0.97rem; font-weight: 650; color: {p['text']};
              box-shadow: 0 3px 10px {p['shadow']}; }}
    .scd-dot {{ display: inline-block; width: 14px; height: 14px; border-radius: 50%;
              margin-right: 8px; vertical-align: -2px; border: 1px solid rgba(0,0,0,0.18); }}
    /* ---- metrics / buttons / widgets ---- */
    div[data-testid="stMetric"] {{ background: {p['surface']}; border: 1px solid {p['border']};
              border-top: 5px solid {p['primary']}; border-radius: 16px; padding: 16px 18px;
              box-shadow: 0 8px 24px {p['shadow']}; }}
    div[data-testid="stMetricLabel"] {{ color: {p['secondary']} !important; font-size: 0.95rem !important; font-weight: 700; white-space: normal !important; overflow: visible !important; }}
    div[data-testid="stMetricLabel"] p {{ white-space: normal !important; overflow: visible !important; }}
    .stButton > button[kind="primary"] *, .stDownloadButton > button[kind="primary"] *,
    .stApp .stButton > button[kind="primary"] p,
    .stApp .stDownloadButton > button[kind="primary"] p {{ color: {p['primary_text']} !important; }}
    .stTabs [aria-selected="true"] *, .stTabs button[aria-selected="true"] * {{ color: {p['primary_text']} !important; }}
    div[data-testid="stMetricValue"] {{ color: {p['heading']} !important; font-size: 1.5rem !important; white-space: normal !important; overflow: visible !important; line-height: 1.25;
              font-weight: 800; font-variant-numeric: tabular-nums; }}
    .stButton > button, .stDownloadButton > button {{ border-radius: 12px; min-height: 50px;
              border: 1.5px solid {p['primary']}; background: {p['surface']}; color: {p['text']};
              font-weight: 750; font-size: 1.02rem; padding: 10px 20px; }}
    .stButton > button:hover, .stDownloadButton > button:hover {{
              border-color: {p['primary']}; color: {p['primary']}; background: {p['elevated']}; }}
    .stButton > button[kind="primary"], .stDownloadButton > button[kind="primary"] {{
              background: {p['primary']}; color: {p['primary_text']}; border: none;
              box-shadow: 0 10px 24px {p['shadow']}; }}
    .stButton > button[kind="primary"]:hover {{ background: {p['primary_hover']}; color: {p['primary_text']}; }}
    .stButton > button:disabled {{ background: {p['disabled_bg']}; color: {p['disabled_text']}; border-color: {p['disabled_border']}; box-shadow: none; }}
    a[data-testid="stPageLink-NavLink"] {{ background: {p['surface']}; border: 1.5px solid {p['primary']};
              border-radius: 12px; padding: 12px 20px; font-weight: 800; color: {p['primary']} !important;
              font-size: 1.05rem; box-shadow: 0 8px 20px {p['shadow']}; }}
    div[data-testid="stExpander"] {{ background: {p['surface']}; border: 1px solid {p['border']};
              border-radius: 14px; box-shadow: 0 4px 16px {p['shadow']}; }}
    div[data-testid="stVerticalBlockBorderWrapper"] {{ background: {p['surface']};
              border: 1px solid {p['border']} !important; border-radius: 18px !important;
              box-shadow: 0 10px 28px {p['shadow']}; padding: 8px 10px; }}
    .stTabs [data-baseweb="tab-list"] {{ gap: 8px; flex-wrap: wrap; }}
    .stTabs [data-baseweb="tab"] {{ background: {p['surface']}; border: 1px solid {p['border']};
              border-radius: 999px; padding: 10px 20px; font-size: 1.02rem; font-weight: 700; color: {p['text']}; }}
    .stTabs [aria-selected="true"] {{ background: {p['primary']} !important; color: {p['primary_text']} !important;
              border-color: {p['primary']}; }}
    div[data-testid="stAlert"] {{ border-radius: 14px; font-size: 1.02rem; }}
    div[data-testid="stDataFrame"], div[data-testid="stTable"] {{ background: {p['surface']};
              border: 1px solid {p['border']}; border-radius: 14px; overflow: hidden; }}
    img {{ border-radius: 14px; }}
    [data-testid="stImageCaption"] {{ color: {p['secondary']} !important; font-size: 0.95rem; text-align: center; }}
    .stSlider [data-baseweb="slider"] div {{ color: {p['primary']}; }}
    /* ---- theme-aware widgets (inputs, tables, alerts) ---- */
    .stApp [data-baseweb="input"] input, .stApp [data-baseweb="textarea"] textarea,
    .stApp [data-baseweb="select"] > div {{ background: {p['input_bg']} !important;
              color: {p['text']} !important; border-color: {p['border']} !important; }}
    .stApp [data-testid="stNumberInput"] input {{ background: {p['input_bg']} !important; color: {p['text']} !important; }}
    .stApp [data-testid="stFileUploaderDropzone"] {{ background: {p['elevated']} !important;
              border: 1.5px dashed {p['primary']} !important; color: {p['text']} !important; }}
    .stApp div[data-testid="stAlert"] {{ background: {p['elevated']} !important; color: {p['text']} !important;
              border: 1px solid {p['border']}; }}
    .stApp div[data-testid="stAlert"] * {{ color: {p['text']} !important; }}
    .stApp table {{ color: {p['text']} !important; background: {p['surface']} !important; }}
    .stApp th {{ background: {p['elevated']} !important; color: {p['heading']} !important; }}
    .stApp td {{ color: {p['text']} !important; border-color: {p['border']} !important; }}
    section[data-testid="stSidebar"] [data-baseweb="select"] > div {{
              background: rgba(255,255,255,0.14) !important; border-color: rgba(255,255,255,0.5) !important; }}
    section[data-testid="stSidebar"] [data-baseweb="select"] * {{ color: #FFFFFF !important; }}
    .stApp [data-testid="stMarkdownContainer"] {{ color: {p['text']}; }}
    .stApp code {{ background: {p['elevated']} !important; color: {p['text']} !important; }}

    .scd-hero-badge {{ display: inline-block; border: 1.5px solid rgba(255,255,255,0.65);
              color: #FFFFFF; border-radius: 999px; padding: 5px 16px; font-size: 0.82rem;
              font-weight: 800; letter-spacing: 0.16em; text-transform: uppercase; margin-bottom: 16px; }}
    .scd-hero-badge .dot {{ color: {p['accent2']}; }}

    /* primary button label must stay readable (markdown p inside) */
    .stApp button[data-testid="stBaseButton-primary"],
    .stApp button[data-testid="stBaseButton-primary"] *,
    .stApp button[data-testid="stBaseButton-primary"] p,
    .stApp .stDownloadButton button[kind="primary"] *,
    .stApp .stDownloadButton button[kind="primary"] p {{ color: {p['primary_text']} !important; }}
    /* sidebar selectbox (react-aria) readable on dark sidebar */
    section[data-testid="stSidebar"] input,
    section[data-testid="stSidebar"] [data-testid="stSelectbox"] input {{
              background: rgba(255,255,255,0.14) !important; color: #FFFFFF !important;
              border: 1px solid rgba(255,255,255,0.5) !important; border-radius: 10px; }}
    section[data-testid="stSidebar"] [data-testid="stSelectbox"] button {{
              background: rgba(255,255,255,0.14) !important; color: #FFFFFF !important; }}

    section[data-testid="stSidebar"] [data-testid="stSelectbox"] > div,
    section[data-testid="stSidebar"] [data-testid="stSelectbox"] div[role="group"] {{
              background: rgba(255,255,255,0.14) !important; border-radius: 10px; }}
    header[data-testid="stHeader"] {{ background: transparent; }}
    {nasa_css}
    </style>""", unsafe_allow_html=True)

def init_state(state=None):
    ss = st.session_state if state is None else state
    ss.setdefault("params", dict(DEFAULT_PARAMS))
    ss.setdefault("meta", {"title": "Satellite Image Change Detection System",
                           "author": "Daim Ali",
                           "institution": "Muhammad Nawaz Sharif University of Agriculture, Multan",
                           "supervisor": "", "study_area": "", "version": "1.0"})
    ss.setdefault("done", {})          # step name -> True
    pending = ss.pop("_pending_theme", None)
    if pending in THEMES:
        ss["scd_theme"] = pending
    if ss.get("scd_theme") not in THEMES:
        ss["scd_theme"] = DEFAULT_THEME
    get_palette(ss)
    ss.setdefault("notice", None)
    if state is None and "temp_dir" not in ss:
        ss["temp_dir"] = tempfile.mkdtemp(prefix="scd_session_")
    return ss

def reset_session():
    ss = st.session_state
    tmp = ss.get("temp_dir")
    if tmp and os.path.isdir(tmp):
        shutil.rmtree(tmp, ignore_errors=True)
    theme = ss.get("scd_theme", DEFAULT_THEME)
    for key in list(ss.keys()):
        del ss[key]
    ss["scd_theme"] = theme
    init_state()
    st.session_state["notice"] = "Session reset: state cleared and temporary files deleted."

def save_upload(uploaded, subdir=""):
    """Save an uploaded file into the per-session temp dir; return (path, sha256)."""
    ss = init_state()
    folder = os.path.join(ss["temp_dir"], subdir)
    os.makedirs(folder, exist_ok=True)
    data = uploaded.getvalue()
    safe = os.path.basename(uploaded.name).replace("/", "_") or "upload.tif"
    path = os.path.join(folder, safe)
    with open(path, "wb") as f:
        f.write(data)
    return path, core.sha256_bytes(data)

# Keys that hold results derived from an earlier step; cleared on invalidation
# so stale evaluation/report artefacts can never survive an input change.
_RESULT_KEYS = {"Preprocess": "preprocess", "Register": "registration",
                "Enhance": "enhance", "Detect Change": "detection",
                "Analysis": "analysis", "Statistics": "statistics",
                "Viewer": "viewer", "Report": "report"}

def invalidate_from(step, state=None):
    """Changing an early step invalidates later results (Ch.8.12) + amber notice."""
    ss = st.session_state if state is None else state
    idx = STEPS.index(step)
    cleared = []
    for name in STEPS[idx + 1:]:
        if ss.get("done", {}).pop(name, None):
            cleared.append(name)
        k = _RESULT_KEYS.get(name)
        if k and k in ss:
            del ss[k]
    if step in ("Upload", "Preprocess"):
        ss.pop("aligned", None)
    if step in ("Upload", "Preprocess", "Register"):
        ss.pop("_reg_candidate", None)
    if step in ("Upload", "Preprocess", "Register", "Detect Change"):
        ss.pop("evaluation", None)
    if idx <= STEPS.index("Detect Change"):
        ss.pop("report_pdf", None); ss.pop("report_zip", None)
    if cleared and state is None:
        ss["notice"] = (f"Earlier step changed: results for {', '.join(cleared)} were "
                        "invalidated. Please re-run those steps.")
    return cleared

def mark_done(step, state=None):
    ss = st.session_state if state is None else state
    ss.setdefault("done", {})[step] = True

def show_notice():
    notice = st.session_state.pop("notice", None)
    kind = st.session_state.pop("notice_kind", "warning")
    if notice:
        (st.info if kind == "info" else st.warning)(notice)

def _dataset_label():
    inputs = st.session_state.get("inputs") or {}
    sample = inputs.get("sample") or {}
    if sample.get("title"):
        return sample["title"]
    t1, t2 = inputs.get("t1") or {}, inputs.get("t2") or {}
    if t1.get("name") and t2.get("name"):
        return f"{t1['name']} → {t2['name']}"
    return None

def sidebar_stepper(current=None):
    ss = init_state()
    with st.sidebar:
        theme_picker()
        st.divider()
        st.markdown("### 🛰 Satellite Change")
        st.caption("Compares two satellite images and shows the change.")
        done_count = sum(1 for s in STEPS if ss.get("done", {}).get(s))
        st.caption(f"{done_count} / {len(STEPS)} steps complete")
        st.progress(done_count / len(STEPS))
        label = _dataset_label()
        if label:
            st.caption(f"Area: {label}")
        for i, step in enumerate(STEPS, 1):
            done = ss.get("done", {}).get(step)
            mark = "✓" if done else "●" if step == current else "○"
            cls = "scd-step-current" if step == current else \
                  "scd-step-done" if done else "scd-step-todo"
            st.markdown(f'<span class="scd-step {cls}">{mark} {STEP_LABELS[step]}</span>',
                        unsafe_allow_html=True)
        st.divider()
        if st.button("🔄 Start again (Reset)", width="stretch"):
            reset_session(); st.rerun()
        st.caption("If you are not sure what to do, press a sample area button on the Home page — "
                   "everything will be done automatically.")

def page_setup(title, caption="", step=None):
    init_state(); inject_css(); sidebar_stepper(current=step); show_notice()
    if step and step in STEP_LABELS:
        idx = STEPS.index(step) + 1
        st.markdown(f'<div class="scd-eyebrow">Step {idx} / {len(STEPS)}</div>',
                    unsafe_allow_html=True)
        st.title(STEP_LABELS[step])
        what, press = STEP_HELP[step]
        st.markdown(f'<div class="scd-explain"><b>What happens on this page?</b> {what}<br>'
                    f'<b>What to do now:</b> {press}</div>', unsafe_allow_html=True)
    else:
        st.title(title)
        if caption:
            st.caption(caption)

def next_step_button(step):
    """Clear 'Next step' navigation at the end of a page."""
    if step not in STEPS:
        return
    idx = STEPS.index(step)
    st.divider()
    if idx + 1 < len(STEPS):
        nxt = STEPS[idx + 1]
        c1, c2 = st.columns([1, 2])
        with c1:
            if st.button(f"Next step → {STEP_LABELS[nxt]}", type="primary",
                         width="stretch", key=f"next_{step}"):
                st.switch_page(STEP_PAGES[nxt])
        with c2:
            st.caption("When you have finished on this page, go to the next step. "
                       "You can come back using the menu on the left.")
    else:
        st.success("🎉 This is the final step — download the PDF report to complete your work!")

def empty_state(title, message, next_step=None):
    """Prerequisite empty state: what is missing, why, and the button that fixes it."""
    st.markdown(f'<div class="scd-empty"><h4>{title}</h4>'
                f'<p class="scd-muted">{message}</p></div>', unsafe_allow_html=True)
    if next_step and next_step in STEP_PAGES:
        try:
            st.page_link(STEP_PAGES[next_step],
                         label=f"Go to {STEPS.index(next_step) + 1} · {next_step} →")
        except Exception:
            st.markdown(f"Use the sidebar navigation to open **{next_step}**.")
    # One-click escape hatch: bundled real sample areas work fully offline.
    render_sample_cards(key_prefix="empty", compact=True)

def require(key, step_label, hint, next_step=None):
    """Prerequisite guard. Returns True if data present, else renders empty state."""
    if st.session_state.get(key):
        return True
    empty_state(f"No {step_label} data yet", hint, next_step=next_step)
    return False

def friendly_error(step, exc):
    log.error("Step %s failed:\n%s", step, traceback.format_exc())
    st.error(f"⚠ There was a problem with {step}: {exc}")
    st.caption("Do not worry — your previous result has not been lost. Try again, "
               "or press a sample area result button on the Home page.")

# ---------- band dict / stack helpers ----------
def band_names_for(sensor):
    return RGB_NAMES if sensor == "Generic RGB" else BAND_NAMES

def stack_from_bands(bands, names):
    return np.stack([np.asarray(bands[n], "float32") for n in names])

def bands_from_stack(stack, names):
    return {n: np.asarray(stack[i], "float32") for i, n in enumerate(names)}

def display_rgb(bands, p_low=2, p_high=98):
    return core.composite(bands, "true-colour", p_low, p_high)

def pixel_area_or_default(profile, fallback_m=10.0):
    """(area_m2, note). Falls back with a clear note for RGB/geographic inputs."""
    try:
        return core.pixel_area_m2(profile), None
    except Exception:
        return fallback_m * fallback_m, (f"No projected CRS: areas assume {fallback_m:g} m pixels. "
                                         "Reproject to UTM for defensible hectares.")

def fmt_pct(p):
    return "not defined" if p is None else f"{p:.2f}%"

def legend_markdown(cls=None, valid=None):
    """Colour legend in plain words (Okabe-Ito map colours unchanged)."""
    chips = []
    for cid in sorted(CLASS_COLORS):
        label = CLASS_PLAIN.get(cid, CLASS_NAMES[cid])
        extra = ""
        if cls is not None and valid is not None and int(valid.sum()):
            pct = 100.0 * float(((cls == cid) & valid).sum()) / float(valid.sum())
            ha = float(((cls == cid) & valid).sum()) * 100.0 / 10000.0
            extra = f" — {ha:,.2f} ha ({pct:.2f}%)"
        chips.append(f'<span><i class="scd-dot" style="background:{CLASS_COLORS[cid]}"></i>'
                     f'{label}{extra}</span>')
    st.markdown('<div class="scd-legend">' + "".join(chips) + "</div>",
                unsafe_allow_html=True)
    st.caption("The meaning of each colour on the map is shown above. The colours can also "
               "be told apart by colour-blind readers (Okabe-Ito palette).")

def params_json_bytes():
    ss = st.session_state
    inputs = ss.get("inputs") or {}
    payload = {"params": ss.get("params", {}), "meta": ss.get("meta", {}),
               "sensor": ss.get("sensor"),
               "inputs": {"boa_offset": inputs.get("boa_offset"),
                          "mapping": inputs.get("mapping"),
                          "sample": (inputs.get("sample") or {}).get("area_id"),
                          **{k: {kk: vv for kk, vv in (v or {}).items()
                                 if kk in ("name", "sha256", "date", "sensor",
                                           "boa_offset", "product_id", "tile")}
                             for k, v in inputs.items() if isinstance(v, dict)
                             and k in ("t1", "t2")}}}
    return json.dumps(payload, indent=2, default=str).encode("utf-8")

def load_params_json(data: bytes):
    payload = json.loads(data.decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("Session JSON must be an object with 'params' / 'meta' keys.")
    if "params" in payload:
        if not isinstance(payload["params"], dict):
            raise ValueError("'params' in session JSON must be an object.")
        st.session_state["params"] = {**DEFAULT_PARAMS, **payload["params"]}
    if "meta" in payload:
        st.session_state["meta"] = {**st.session_state.get("meta", {}), **payload["meta"]}
    return payload

def aligned_data(state=None):
    """(bands1, bands2, valid, names) from registration if done else preprocess."""
    ss = st.session_state if state is None else state
    if ss.get("aligned"):
        a = ss["aligned"]
        return a["bands1"], a["bands2"], a["valid"], a["names"]
    if ss.get("preprocess"):
        p = ss["preprocess"]
        return p["bands1"], p["bands2"], p["valid"], p["names"]
    return None

def checkerboard(rgb1, rgb2, tiles=8):
    h, w = rgb1.shape[:2]
    out = rgb1.copy()
    th, tw = max(1, h // tiles), max(1, w // tiles)
    for i in range(tiles):
        for j in range(tiles):
            if (i + j) % 2:
                out[i*th:(i+1)*th if i < tiles-1 else h,
                    j*tw:(j+1)*tw if j < tiles-1 else w] = \
                    rgb2[i*th:(i+1)*th if i < tiles-1 else h,
                         j*tw:(j+1)*tw if j < tiles-1 else w]
    return out

def blend(rgb1, rgb2, alpha):
    return np.clip((1-alpha)*np.asarray(rgb1, "float32") + alpha*np.asarray(rgb2, "float32"),
                   0, 255).astype("uint8")

# =====================================================================
# One-click sample study areas (data/sample/<area_id>/)
# Contract: t1.tif t2.tif t1_scl.tif t2_scl.tif metadata.json with
# {"area_id","title","expected_change","sensor",
#  "t1":{"date","product_id","tile","cloud_percent","boa_add_offset",
#        "file","scl_file","sha256"}, "t2":{...}, "bbox","crs",
#  "band_mapping":{"blue":1,"green":2,"red":3,"nir":4,"swir1":5},
#  "attribution","download_date"}
# Discovery is dynamic: any folder with a valid metadata.json appears.
# =====================================================================

def _parse_date(value):
    """ISO date/datetime string (or date) -> datetime.date. Raises ValueError."""
    if isinstance(value, datetime.datetime):
        return value.date()
    if isinstance(value, datetime.date):
        return value
    text = str(value).strip()
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%d-%m-%Y"):
        try:
            return datetime.datetime.strptime(text[:10], fmt).date()
        except ValueError:
            continue
    return datetime.datetime.fromisoformat(text.replace("Z", "+00:00")).date()

def parse_sample_metadata(meta, base_dir):
    """Validate/normalise one metadata.json dict. Returns an area dict with
    resolved file paths; raises ValueError with a human-readable reason."""
    if not isinstance(meta, dict):
        raise ValueError("metadata.json is not a JSON object")
    base = Path(base_dir)
    area_id = str(meta.get("area_id") or base.name)
    sensor = meta.get("sensor") or "Sentinel-2 L2A"
    if sensor not in SENSORS:
        raise ValueError(f"unknown sensor {sensor!r}")
    mapping_raw = meta.get("band_mapping") or {n: i + 1 for i, n in enumerate(BAND_NAMES)}
    mapping = {}
    for name in band_names_for(sensor):
        if name not in mapping_raw:
            raise ValueError(f"band_mapping is missing '{name}'")
        mapping[name] = int(mapping_raw[name])
    dates = {}
    for key in ("t1", "t2"):
        sub = meta.get(key)
        if not isinstance(sub, dict):
            raise ValueError(f"metadata is missing the '{key}' object")
        fname = sub.get("file") or f"{key}.tif"
        path = base / fname
        # Deployed copy: GeoTIFFs are not in the repo. The area must
        # still be listed from metadata.json; scenes are downloaded
        # on first use by core.sample_fetch (see build_sample_inputs).
        scl_name = sub.get("scl_file") or sub.get("mask_file")
        scl_path = (base / scl_name) if scl_name else None
        dates[key] = {
            "date": _parse_date(sub.get("date")),
            "product_id": sub.get("product_id") or "",
            "tile": sub.get("tile") or "",
            "cloud_percent": sub.get("cloud_percent"),
            "boa_add_offset": int(sub.get("boa_add_offset", sub.get("boa_offset", 0)) or 0),
            "file": fname, "path": str(path),
            "scl_file": scl_name,
            "scl_path": str(scl_path) if scl_path else None,
            "local": path.is_file(),
            "sha256": sub.get("sha256") or "",
        }
    if not dates["t1"]["date"] < dates["t2"]["date"]:
        raise ValueError("T1 date must be earlier than T2 date")
    return {"area_id": area_id,
            "title": meta.get("title") or area_id.replace("_", " ").replace("-", " ").title(),
            "expected_change": meta.get("expected_change") or "",
            "sensor": sensor, "dir": str(base), "mapping": mapping,
            "t1": dates["t1"], "t2": dates["t2"],
            "bbox": meta.get("bbox"), "crs": meta.get("crs"),
            "attribution": meta.get("attribution") or
                           "Contains modified Copernicus Sentinel data.",
            "download_date": meta.get("download_date") or "",
            "needs_download": not all(dates[k]["local"] for k in ("t1", "t2")),
            "metadata": meta}

def discover_sample_areas(root=None):
    """(areas, problems): scan data/sample/*/metadata.json dynamically.
    Missing folder -> ([], []); broken areas are reported, never fatal."""
    root = Path(root) if root is not None else SAMPLE_ROOT
    areas, problems = [], []
    if not root.is_dir():
        return areas, problems
    for meta_path in sorted(root.glob("*/metadata.json")):
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            areas.append(parse_sample_metadata(meta, meta_path.parent))
        except Exception as exc:
            problems.append(f"{meta_path.parent.name}: {exc}")
    areas.sort(key=lambda a: a["title"].lower())
    return areas, problems

def build_sample_inputs(area):
    """Build the exact session 'inputs' structure a validated real upload
    produces (see module docstring), from a discovered sample area."""
    sensor, mapping = area["sensor"], dict(area["mapping"])
    # Deployed copy (GitHub/Streamlit Cloud) has no bundled GeoTIFFs:
    # fetch the same public Sentinel-2 scenes on first use. If the app
    # folder is read-only, scenes land in a temp cache dir instead.
    if not all(Path(area[k]["path"]).is_file() for k in ("t1", "t2")):
        from core.sample_fetch import materialise_sample_area
        dest = materialise_sample_area(area["dir"])
        area = dict(area, dir=str(dest))
        for key in ("t1", "t2"):
            sub = dict(area[key])
            sub["path"] = str(dest / sub["file"])
            if sub.get("scl_file"):
                sub["scl_path"] = str(dest / sub["scl_file"])
            sub["local"] = Path(sub["path"]).is_file()
            area[key] = sub
    inputs, warnings = {}, []
    for key in ("t1", "t2"):
        sub = area[key]
        meta, profile = core.open_metadata(sub["path"])   # validate by opening
        sha = core.sha256_file(sub["path"])
        if sub.get("sha256") and sub["sha256"].lower() != sha:
            warnings.append(f"{key.upper()} SHA-256 differs from metadata.json "
                            "(file changed since download); using the computed hash.")
        for name, idx in mapping.items():
            if idx > meta["count"]:
                raise ValueError(f"Band mapping for '{name}' (index {idx}) exceeds "
                                 f"the {key.upper()} file band count ({meta['count']}).")
        entry = {"path": sub["path"], "name": sub["file"], "sha256": sha,
                 "date": sub["date"], "sensor": sensor, "meta": meta,
                 "profile": profile, "boa_offset": sub["boa_add_offset"],
                 "product_id": sub["product_id"], "tile": sub["tile"],
                 "cloud_percent": sub["cloud_percent"]}
        if sub.get("scl_path") and Path(sub["scl_path"]).is_file():
            core.open_metadata(sub["scl_path"])
            entry["mask_path"] = sub["scl_path"]
        inputs[key] = entry
    m1, m2 = inputs["t1"]["meta"], inputs["t2"]["meta"]
    if m1["count"] != m2["count"]:
        raise ValueError(f"Band counts differ (T1 {m1['count']} vs T2 {m2['count']}).")
    overlap = core.geographic_overlap(m1, m2)
    if overlap is not None and overlap < 0.6:
        warnings.append(f"Geographic overlap is {overlap*100:.1f}% (below 60%).")
    if m1["crs"] and m2["crs"] and m1["crs"] != m2["crs"]:
        warnings.append("CRS differs between dates; T2 will be reprojected onto the T1 grid.")
    if not any(inputs[k].get("mask_path") for k in ("t1", "t2")):
        warnings.append("No SCL mask in this sample area: clouds are not removed.")
    inputs.update({"mapping": mapping,
                   "boa_offset": area["t1"]["boa_add_offset"],
                   "overlap": overlap, "warnings": warnings,
                   "sample": {"area_id": area["area_id"], "title": area["title"],
                              "expected_change": area["expected_change"],
                              "attribution": area["attribution"],
                              "bbox": area["bbox"], "crs": area["crs"],
                              "download_date": area["download_date"],
                              "dir": area["dir"]}})
    return inputs

def apply_sample_area(area, state=None):
    """Load a sample area into session state exactly as a real upload would.
    Returns the inputs dict. Downstream results are invalidated."""
    ss = init_state(state)
    inputs = build_sample_inputs(area)
    ss["inputs"] = inputs
    ss["sensor"] = area["sensor"]
    invalidate_from("Upload", state=ss)
    mark_done("Upload", state=ss)
    meta = ss.setdefault("meta", {})
    meta["study_area"] = area["title"]
    if state is None:
        # Upload-page widgets sync from inputs on their next render
        # (setting widget keys after instantiation would raise).
        ss["_pending_widget_sync"] = True
        ss["notice_kind"] = "info"
        ss["notice"] = (f"Area loaded: {area['title']} "
                        f"({area['t1']['date']} → {area['t2']['date']}). "
                        "Now press the result button, or continue step by step.")
    return inputs

def sample_thumbnail(area, which="t2", max_side=512):
    """True-colour thumbnail (percentile stretch) from a sample GeoTIFF.
    Decimated read so large scenes stay cheap; returns HxWx3 uint8 or None."""
    try:
        import rasterio
        from rasterio.enums import Resampling as RioResampling
        sub, mapping = area[which], area["mapping"]
        boa = sub["boa_add_offset"]
        with rasterio.open(sub["path"]) as src:
            scale = min(1.0, max_side / max(src.width, src.height))
            out_h = max(1, int(src.height * scale)); out_w = max(1, int(src.width * scale))
            bands = {}
            for name in ("red", "green", "blue"):
                arr = src.read(int(mapping[name]), out_shape=(out_h, out_w),
                               resampling=RioResampling.average).astype("float32")
                if src.nodata is not None:
                    arr[arr == np.float32(src.nodata)] = np.nan
                bands[name] = (arr + np.float32(boa)) / np.float32(10000.0)
        return core.composite(bands, "true-colour", 2, 98)
    except Exception:
        return _remote_thumbnail(area, which, max_side)

def _remote_thumbnail(area, which="t2", max_side=512):
    """Thumbnail straight from the public COGs when no local GeoTIFF
    exists (deployed copy). Returns HxWx3 uint8 or None."""
    try:
        import rasterio
        from rasterio.enums import Resampling as RioResampling
        from core.sample_fetch import _window_for
        urls = area["metadata"]["source_urls"][which]
        boa = area[which]["boa_add_offset"]
        bands = {}
        for name in ("red", "green", "blue"):
            with rasterio.open(urls[name]) as src:
                from rasterio.windows import Window
                col0, row0, size = _window_for(src, area["bbox"], area["metadata"].get("aoi_center_lonlat"), area["metadata"].get("aoi_size_px"))
                arr = src.read(1, window=Window(col0, row0, size, size),
                               out_shape=(384, 384),
                               resampling=RioResampling.average).astype("float32")
            arr[arr == 0] = np.nan
            # COG DN already has BOA offset subtracted; undo to ESA DN,
            # then apply the recorded offset like the local path does.
            bands[name] = (arr + 1000.0 + float(boa)) / 10000.0
        return core.composite(bands, "true-colour", 2, 98)
    except Exception:
        log.exception("Remote thumbnail failed for %s", area.get("area_id"))
        return None

@st.cache_data(show_spinner=False, max_entries=32)
def _cached_thumbnail(path, mtime, size, mapping_json, boa, which):
    area = {"mapping": json.loads(mapping_json),
            which: {"path": path, "boa_add_offset": boa}}
    return sample_thumbnail(area, which=which)

@st.cache_data(show_spinner=False, max_entries=32)
def _cached_remote_thumbnail(area_id, which, metadata_json, boa):
    area = {"area_id": area_id, "mapping": {},
            "bbox": json.loads(metadata_json).get("bbox"),
            "metadata": json.loads(metadata_json),
            which: {"path": "", "boa_add_offset": boa}}
    return _remote_thumbnail(area, which=which)

def _thumbnail_for(area, which="t2"):
    sub = area[which]
    if Path(sub["path"]).is_file():
        try:
            stat = os.stat(sub["path"])
            return _cached_thumbnail(sub["path"], stat.st_mtime, stat.st_size,
                                     json.dumps(area["mapping"], sort_keys=True),
                                     sub["boa_add_offset"], which)
        except Exception:
            return sample_thumbnail(area, which=which)
    # Deployed copy: preview straight from the public COGs (cached).
    try:
        return _cached_remote_thumbnail(
            area["area_id"], which,
            json.dumps(area["metadata"], sort_keys=True),
            sub["boa_add_offset"])
    except Exception:
        return None

def _sample_headline(area_id):
    """Measured headline result from outputs/sample-results/<area>/stats.csv."""
    import csv as _csv
    path = ROOT / "outputs" / "sample-results" / area_id / "stats.csv"
    try:
        vals = {}
        with open(path, newline="", encoding="utf-8") as f:
            for row in _csv.DictReader(f):
                vals[(row.get("section"), row.get("metric"))] = row.get("value")
        pct = float(vals[("change", "percent_change")])
        ha = float(vals[("change", "changed_area_ha")])
        return pct, ha
    except Exception:
        return None

def render_sample_cards(key_prefix="sample", compact=False, show_pipeline=True):
    """Sample area cards in plain language with real thumbnails + headline
    measured results. Returns True if a sample was loaded / pipeline run."""
    areas, problems = discover_sample_areas()
    st.markdown("## 🌍 Choose an area — the result will be created automatically" if not compact
                else "## 🌍 Or choose a ready-made sample area")
    if not areas:
        st.info("No sample areas were found in this copy. Upload your own two images above, "
                "and the app will do the same work.")
        for problem in problems:
            st.caption(f"⚠ Sample area skipped — {problem}")
        return False
    if any(a.get("needs_download") for a in areas):
        st.markdown("These are **real satellite images**. Press the large button on any "
                    "card — the images download automatically the first time, then the "
                    "app compares them and creates the result map. No account is needed.")
    else:
        st.markdown("These are **real satellite images** already included in the app — "
                    "no download or account is needed. Press the large button on any card, "
                    "and the app will compare the images and create the result map automatically.")
    acted = False
    cols = st.columns(2)
    for i, area in enumerate(areas):
        plain_title, plain_desc = SAMPLE_PLAIN.get(
            area["area_id"], (area["title"], area["expected_change"]))
        with cols[i % 2]:
            with st.container(border=True):
                thumb = _thumbnail_for(area, "t2")
                if thumb is not None:
                    st.image(thumb, width="stretch",
                             caption=f"{plain_title.split('—')[0].strip()} — later image ({area['t2']['date'].year})")
                else:
                    st.markdown(
                        '<div style="background:linear-gradient(135deg,#000814,#0B3D91);'
                        'color:#FFFFFF;border-radius:12px;padding:42px 16px;'
                        'text-align:center;font-size:1.05rem">🛰️ Satellite image<br>'
                        '<span style="font-size:0.9rem;opacity:0.85">'
                        'Downloads automatically when you press the button below'
                        '</span></div>', unsafe_allow_html=True)
                st.markdown(f"### {plain_title}")
                st.markdown(plain_desc)
                st.markdown(f"**Earlier image:** {area['t1']['date']} &nbsp;·&nbsp; "
                            f"**Later image:** {area['t2']['date']}")
                head = _sample_headline(area["area_id"])
                if head:
                    st.markdown(f'<span class="scd-result-chip">Result: {head[0]:.2f}% of the area '
                                f'changed · {head[1]:,.2f} hectares</span>',
                                unsafe_allow_html=True)
                if show_pipeline and st.button(
                        "▶ View this area's result", type="primary", width="stretch",
                        key=f"{key_prefix}_run_{area['area_id']}",
                        help="The app will clean and align the images, find the changes, "
                             "and create the result automatically."):
                    try:
                        _spin = ("Downloading satellite images… first time only, "
                                 "please wait" if area.get("needs_download")
                                 else "Comparing the images… please wait a moment")
                        with st.spinner(_spin):
                            apply_sample_area(area)
                            summary = run_full_pipeline()
                        st.session_state["pipeline_summary"] = summary
                        st.success("✅ The result is ready! See it below, or open "
                                   "**7 · Results** and **8 · Map Viewer** from the left menu.")
                        acted = True
                    except Exception as exc:
                        friendly_error("Creating the result", exc)
                if st.button("Load only (I will do the steps myself)",
                             width="stretch", key=f"{key_prefix}_load_{area['area_id']}"):
                    try:
                        _spin = ("Downloading satellite images… first time only, "
                                 "please wait" if area.get("needs_download")
                                 else f"Loading {plain_title}…")
                        with st.spinner(_spin):
                            apply_sample_area(area)
                        st.success("✅ Loaded. Now go to "
                                   "**2 · Clean Images** in the left menu.")
                        acted = True
                    except Exception as exc:
                        friendly_error("Loading the sample", exc)
                st.caption(area["attribution"])
    for problem in problems:
        st.caption(f"⚠ Sample area skipped — {problem}")
    if acted:
        st.rerun()
    return acted

# =====================================================================
# Headless pipeline (same session structures the pages produce)
# =====================================================================

def _load_date_bands(inputs, key, names, mapping, mask_snow=True):
    entry = inputs[key]
    sensor = entry.get("sensor") or "Sentinel-2 L2A"
    boa = entry.get("boa_offset", inputs.get("boa_offset", 0))
    raw, _profile, meta = core.read_raw(entry["path"])
    bands = {}
    for n in names:
        dn = raw[mapping[n] - 1].astype("float32")
        if meta.get("nodata") is not None:
            dn[dn == np.float32(meta["nodata"])] = np.nan
        bands[n] = core.to_reflectance(dn, sensor, boa)
        bands[n][~np.isfinite(dn)] = np.nan
    valid = np.all(np.isfinite(stack_from_bands(bands, names)), axis=0)
    breakdown = {"nodata": 100.0 * float((~valid).mean()), "cloud": 0.0,
                 "shadow": 0.0, "snow": 0.0, "valid": 100.0 * float(valid.mean())}
    mask_used = False
    if entry.get("mask_path"):
        mraw, _, _ = core.read_raw(entry["mask_path"])
        m = mraw[0]
        if m.shape != valid.shape:
            import cv2
            m = cv2.resize(m, (valid.shape[1], valid.shape[0]),
                           interpolation=cv2.INTER_NEAREST)
        if sensor == "Sentinel-2 L2A":
            scl = np.nan_to_num(m).astype(int)
            mvalid = core.sentinel2_valid_mask(scl, mask_snow=mask_snow)
            breakdown = core.mask_breakdown_scl(scl, mask_snow=mask_snow)
        elif "Landsat" in sensor:
            qa = np.nan_to_num(m).astype("uint16")
            mvalid = core.landsat_valid_mask(qa)
            breakdown = core.mask_breakdown_qa(qa)
        else:
            mvalid = m > 0
        valid = valid & mvalid
        breakdown["valid"] = 100.0 * float(valid.mean())
        mask_used = True
    return bands, valid, breakdown, mask_used

def run_preprocess(state, params=None, denoise="median", hist_match=False):
    params = params or state.get("params") or dict(DEFAULT_PARAMS)
    inputs, sensor = state["inputs"], state.get("sensor", "Sentinel-2 L2A")
    names = band_names_for(sensor)
    mapping = inputs.get("mapping") or {n: i + 1 for i, n in enumerate(names)}
    mask_snow = bool(params.get("mask_snow", True))
    b1, v1, br1, used1 = _load_date_bands(inputs, "t1", names, mapping, mask_snow)
    b2, v2, br2, used2 = _load_date_bands(inputs, "t2", names, mapping, mask_snow)
    log_lines = [f"Sensor {sensor}; denoise {denoise} "
                 f"(kernel {params.get('median_kernel', 3)}, "
                 f"sigma {params.get('gaussian_sigma', 1.0)}); "
                 f"snow masking {mask_snow}; histogram matching "
                 f"{'on (T2 matched to T1)' if hist_match else 'off (surface reflectance)'}."]
    h = min(v1.shape[0], v2.shape[0]); w = min(v1.shape[1], v2.shape[1])
    if v1.shape != v2.shape:
        log_lines.append(f"Shapes differ {v1.shape} vs {v2.shape}; cropped to {h}x{w} "
                         "for preprocessing (registration aligns geometry next).")
        b1 = {n: a[:h, :w] for n, a in b1.items()}
        b2 = {n: a[:h, :w] for n, a in b2.items()}
        v1, v2 = v1[:h, :w], v2[:h, :w]
    valid = v1 & v2
    if int(valid.sum()) == 0:
        raise ValueError("No valid pixels: every pixel is masked. Choose another date/scene.")
    # "Before" display copies + histogram samples (reflectance, pre-denoise)
    def _hist_sample(bands):
        out = {}
        for n in names:
            v = bands[n][np.isfinite(bands[n])]
            out[n] = v[::max(1, v.size // 20000)] if v.size else v
        return out
    before1 = core.downsample_display(display_rgb(
        {n: np.where(valid, b1[n], np.nan) for n in names}), 900) \
        if all(n in b1 for n in ("red", "green", "blue")) else None
    before2 = core.downsample_display(display_rgb(
        {n: np.where(valid, b2[n], np.nan) for n in names}), 900) \
        if all(n in b2 for n in ("red", "green", "blue")) else None
    hist_before = {"t1": _hist_sample(b1), "t2": _hist_sample(b2)}
    # Mask BEFORE denoise so cloud/shadow values cannot bleed into neighbours.
    s1 = core.apply_valid_mask(stack_from_bands(b1, names), valid)
    s2 = core.apply_valid_mask(stack_from_bands(b2, names), valid)
    s1 = core.denoise_stack(s1, denoise, int(params.get("median_kernel", 3)),
                            float(params.get("gaussian_sigma", 1.0)))
    s2 = core.denoise_stack(s2, denoise, int(params.get("median_kernel", 3)),
                            float(params.get("gaussian_sigma", 1.0)))
    if hist_match:
        s2 = core.normalize_radiometry(s2, s1)
        log_lines.append("Histogram matching applied band-wise (T2 matched to T1, "
                         "finite pixels only).")
    s1 = core.apply_valid_mask(s1, valid); s2 = core.apply_valid_mask(s2, valid)
    state["preprocess"] = {
        "bands1": bands_from_stack(s1, names), "bands2": bands_from_stack(s2, names),
        "valid": valid, "names": names, "valid1": v1, "valid2": v2,
        "breakdown1": br1, "breakdown2": br2,
        "masked_percent": 100.0 * float((~valid).mean()),
        "mask_used": (used1, used2), "log": log_lines,
        "before1": before1, "before2": before2, "hist_before": hist_before,
        "params": {"denoise": denoise,
                   "median_kernel": int(params.get("median_kernel", 3)),
                   "gaussian_sigma": float(params.get("gaussian_sigma", 1.0)),
                   "mask_snow": mask_snow, "hist_match": bool(hist_match),
                   "masked_warning": int(params.get("masked_warning", 30))}}
    mark_done("Preprocess", state=state)
    return state["preprocess"]

def run_registration(state, params=None):
    """Georeferenced path (sample/uploaded GeoTIFFs). Feature-based fallback
    stays on the Register page where the user can review match quality."""
    pre, inputs, names = state["preprocess"], state["inputs"], state["preprocess"]["names"]
    p1, p2 = inputs["t1"]["profile"], inputs["t2"]["profile"]
    if core.grids_aligned(p1, p2) and \
            pre["bands1"]["red"].shape == pre["bands2"]["red"].shape:
        bands2, valid = pre["bands2"], pre["valid"]
        metrics = {"method": "already aligned (same grid)", "inliers": "n/a",
                   "matches": "n/a", "rmse_px": 0.0}
        method = "Georeference (already aligned)"
    elif p1.get("crs") and p2.get("crs"):
        from rasterio.warp import Resampling
        s2 = stack_from_bands(pre["bands2"], names)
        aligned = core.reproject_array_to_reference(s2, p2, p1, Resampling.bilinear)
        v2 = core.reproject_array_to_reference(
            pre["valid2"].astype("float32")[None], p2, p1,
            Resampling.nearest, dst_nodata=0.0)[0] > 0.5
        h, w = pre["valid"].shape
        aligned = aligned[:, :h, :w]; v2 = v2[:h, :w]
        valid = pre["valid1"][:h, :w] & v2 & np.all(np.isfinite(aligned), axis=0)
        aligned = core.apply_valid_mask(aligned, valid)
        bands2 = bands_from_stack(aligned, names)
        metrics = {"method": "reproject to T1 grid (bilinear bands, nearest mask)",
                   "inliers": "n/a", "matches": "n/a", "rmse_px": 0.0}
        method = "Georeference"
    else:
        raise ValueError("Full pipeline needs georeferenced inputs; use the "
                         "Register page (feature-based ORB + RANSAC) for this pair.")
    state["aligned"] = {"bands1": pre["bands1"], "bands2": bands2,
                        "valid": valid, "names": names}
    state["registration"] = {"metrics": metrics, "method": method, "override": False}
    mark_done("Register", state=state)
    return state["registration"]

def run_detection(state, params=None):
    params = params or state.get("params") or dict(DEFAULT_PARAMS)
    b1, b2, valid, names = aligned_data(state)
    inputs, sensor = state["inputs"], state.get("sensor", "")
    rgb_only = sensor == "Generic RGB" or "nir" not in b1
    selected = [n for n in ("blue", "green", "red", "nir", "swir1") if n in b1] \
        if not rgb_only else [n for n in ("red", "green", "blue") if n in b1]
    mag, mvalid = core.change_magnitude(stack_from_bands(b1, selected),
                                        stack_from_bands(b2, selected))
    mvalid = mvalid & valid
    if int(mvalid.sum()) == 0:
        raise ValueError("No valid pixels: every pixel is masked. Choose another date/scene.")
    thr_key = params.get("threshold_method", "otsu")
    raw_mask, t = core.threshold_change(mag, mvalid, method=thr_key,
                                        k=float(params.get("k", 2.0)),
                                        manual=params.get("manual_threshold", 0.2))
    binary = core.clean_mask(raw_mask, min_pixels=int(params.get("min_object", 5)),
                             ksize=int(params.get("morph_kernel", 3))) & mvalid
    if rgb_only:
        cls = np.zeros(mag.shape, "uint8"); cls[binary] = 6
    else:
        cls = core.classify_changes(b1, b2, mvalid,
                                    d_ndvi=float(params.get("d_ndvi", 0.2)),
                                    veg_thr=float(params.get("veg_thr", 0.3)),
                                    ndbi_thr=float(params.get("ndbi_thr", 0.0)),
                                    ndvi_cap=float(params.get("ndvi_cap", 0.2)),
                                    water_thr=float(params.get("water_thr", 0.0)))
        cls = core.add_other_change(cls, binary, mvalid)
        # Feature 6: the class map partitions the flagged change — spectral
        # classes outside the binary mask are not "change" at this threshold
        # (full gain/loss areas live on the Analysis page).
        cls = np.where(binary, cls, 0).astype("uint8")
    pix_area, area_note = pixel_area_or_default(inputs["t1"]["profile"])
    state["detection"] = {
        "mag": mag, "valid": mvalid, "threshold": t, "binary": binary,
        "class_map": cls, "stats": core.change_stats(binary, mvalid, pix_area),
        "class_rows": core.class_area_table(cls, mvalid, pix_area),
        "pix_area": pix_area, "area_note": area_note,
        "params": {"method": "CVA (change vector analysis)", "bands": selected,
                   "diff_source": None, "threshold_method": thr_key,
                   "k": float(params.get("k", 2.0)), "manual": None,
                   "morph_kernel": int(params.get("morph_kernel", 3)),
                   "min_object": int(params.get("min_object", 5))}}
    mark_done("Detect Change", state=state)
    return state["detection"]

def run_analysis(state, params=None):
    """Vegetation / urban / water statistics, same structure as page 6."""
    params = params or state.get("params") or dict(DEFAULT_PARAMS)
    b1, b2, valid, _names = aligned_data(state)
    pix_area, _note = pixel_area_or_default(state["inputs"]["t1"]["profile"])
    analysis = {}
    veg_thr = float(params.get("veg_thr", 0.3)); d_thr = float(params.get("d_ndvi", 0.2))
    if "nir" in b1:
        idx1 = core.ndvi(b1["nir"], b1["red"]); idx2 = core.ndvi(b2["nir"], b2["red"])
        title = "NDVI"
    else:
        idx1 = core.vari(b1["green"], b1["red"], b1["blue"])
        idx2 = core.vari(b2["green"], b2["red"], b2["blue"])
        title = "VARI (approximate)"
    diff = idx2 - idx1
    with np.errstate(invalid="ignore"):
        veg1, veg2 = idx1 > veg_thr, idx2 > veg_thr
        gain = (diff > d_thr) & (idx2 > veg_thr) & valid
        loss = (diff < -d_thr) & (idx1 > veg_thr) & valid
    stats = core.gain_loss_stats(veg1, veg2, valid, pix_area)
    stats["gain_pixels"] = int(gain.sum()); stats["loss_pixels"] = int(loss.sum())
    stats["gain_ha"] = gain.sum() * pix_area / 1e4
    stats["loss_ha"] = loss.sum() * pix_area / 1e4
    stats["net_ha"] = stats["gain_ha"] - stats["loss_ha"]
    def _mean(a):
        v = a[valid & np.isfinite(a)]
        return float(v.mean()) if v.size else float("nan")
    analysis["vegetation"] = {"stats": stats, "veg_thr": veg_thr, "d_ndvi": d_thr,
                              "mean_t1": _mean(idx1), "mean_t2": _mean(idx2),
                              "mode": title}
    if "swir1" in b1 and "nir" in b1:
        ndbi_thr = float(params.get("ndbi_thr", 0.0))
        ndvi_cap = float(params.get("ndvi_cap", 0.2))
        u1 = core.builtup_mask(b1["swir1"], b1["nir"], b1["red"], b1["green"],
                               ndbi_thr, ndvi_cap)
        u2 = core.builtup_mask(b2["swir1"], b2["nir"], b2["red"], b2["green"],
                               ndbi_thr, ndvi_cap)
        analysis["urban"] = {"stats": core.gain_loss_stats(u1, u2, valid, pix_area),
                             "ndbi_thr": ndbi_thr, "ndvi_cap": ndvi_cap, "mode": "NDBI"}
        water_thr = float(params.get("water_thr", 0.0))
        w1 = core.mndwi(b1["green"], b1["swir1"]) > water_thr
        w2 = core.mndwi(b2["green"], b2["swir1"]) > water_thr
        analysis["water"] = {"stats": core.gain_loss_stats(w1, w2, valid, pix_area),
                             "water_thr": water_thr, "mode": "MNDWI"}
    else:
        analysis["urban"] = {"disabled": "requires SWIR1/NIR/red/green"}
        analysis["water"] = {"disabled": "requires green+SWIR1 or green+NIR"}
    state["analysis"] = analysis
    mark_done("Analysis", state=state)
    return analysis

def run_full_pipeline(state=None, params=None):
    """Preprocess → register → enhance(display) → detect → classify →
    analysis → statistics, into session state. Returns a summary dict.
    Viewer/Report remain user steps so the user sees/exports results."""
    ss = init_state(state)
    if not ss.get("inputs"):
        raise ValueError("No inputs loaded: load a sample area or upload T1/T2 first.")
    params = params or ss.get("params") or dict(DEFAULT_PARAMS)
    run_preprocess(ss, params)
    run_registration(ss, params)
    b1, b2, _valid, _names = aligned_data(ss)
    ss["enhance"] = {"rgb1": display_rgb(b1), "rgb2": display_rgb(b2),
                     "params": {"composite": "true-colour", "p_low": 2, "p_high": 98,
                                "gamma": 1.0, "brightness": 0, "contrast": 1.0,
                                "clahe": False, "clahe_clip": 2.0, "clahe_tiles": 8,
                                "unsharp": False, "white_balance": False}}
    mark_done("Enhance", state=ss)
    det = run_detection(ss, params)
    run_analysis(ss, params)
    ms = core.magnitude_stats(det["mag"], det["valid"], det["threshold"])
    ncomp, largest = core.component_stats(det["binary"])
    ss["statistics"] = {"stats": det["stats"], "magnitude": ms,
                        "components": ncomp, "largest": largest,
                        "index_means_t1": core.index_means(
                            {k: np.where(det["valid"], v, np.nan) for k, v in b1.items()}),
                        "index_means_t2": core.index_means(
                            {k: np.where(det["valid"], v, np.nan) for k, v in b2.items()})}
    mark_done("Statistics", state=ss)
    sample = (ss["inputs"].get("sample") or {})
    return {"title": sample.get("title") or "Uploaded pair",
            "expected_change": sample.get("expected_change", ""),
            "date_t1": str(ss["inputs"]["t1"]["date"]),
            "date_t2": str(ss["inputs"]["t2"]["date"]),
            "valid_pixels": det["stats"]["valid_pixels"],
            "changed_pixels": det["stats"]["changed_pixels"],
            "percent_change": det["stats"]["percent_change"],
            "changed_area_ha": det["stats"]["changed_area_ha"],
            "changed_area_km2": det["stats"]["changed_area_km2"],
            "threshold": float(det["threshold"]),
            "masked_percent": ss["preprocess"]["masked_percent"],
            "class_rows": det["class_rows"]}
