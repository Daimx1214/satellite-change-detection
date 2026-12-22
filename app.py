"""Satellite Image Change Detection — Streamlit entry point (v2 redesign).

Home page in plain language + 9 working pages via st.navigation / st.Page.
Core logic, sample data and numbers are unchanged from v1; only the
presentation layer rebuilt (4-theme system, NASA default, plain English).
"""
import datetime

import numpy as np
import streamlit as st

import core
import ui_common as ui

st.set_page_config(page_title="Satellite Image Change Detection", layout="wide",
                   initial_sidebar_state="expanded")


def _result_view(summary):
    """Big, simple result summary: photos, change map, 3 big numbers."""
    plain_title, _ = ui.SAMPLE_PLAIN.get(
        (st.session_state.get("inputs", {}).get("sample") or {}).get("area_id", ""),
        (summary["title"], ""))
    st.markdown(f"## Result: {plain_title}")
    st.markdown(f"The earlier image **{summary['date_t1']}** was compared with "
                f"the later image **{summary['date_t2']}**.")
    # 3 big numbers first — this is the main answer
    biggest = max(summary["class_rows"], key=lambda r: r[2]) if summary["class_rows"] else None
    c1, c2, c3 = st.columns(3)
    c1.metric("How much area changed?", f"{summary['percent_change']:.2f}%")
    c2.metric("Changed area", f"{summary['changed_area_ha']:,.2f} hectare",
              delta=f"{summary['changed_area_km2']:.2f} km²", delta_color="off")
    if biggest:
        plain = ui.CLASS_PLAIN.get(
            [k for k, v in core.CLASS_NAMES.items() if v == biggest[0]][0], biggest[0]) \
            if biggest[0] in core.CLASS_NAMES.values() else biggest[0]
        c3.metric("Largest change", plain.split("(")[0],
                  delta=f"{biggest[2]:,.2f} hectare", delta_color="off")
    # Photos + change map side by side
    det = st.session_state.get("detection") or {}
    enh = st.session_state.get("enhance") or {}
    aligned = ui.aligned_data()
    cols = st.columns(3)
    if enh.get("rgb1") is not None:
        cols[0].image(core.downsample_display(enh["rgb1"], 800),
                      caption=f"Earlier image ({summary['date_t1']})", width="stretch")
    if enh.get("rgb2") is not None:
        cols[1].image(core.downsample_display(enh["rgb2"], 800),
                      caption=f"Later image ({summary['date_t2']})", width="stretch")
    if det.get("class_map") is not None and aligned:
        base = enh.get("rgb2") if enh.get("rgb2") is not None else ui.display_rgb(aligned[1])
        overlay = core.overlay_classes(base, det["class_map"], 0.75)
        cols[2].image(core.downsample_display(overlay, 800),
                      caption="Change map — coloured areas have changed",
                      width="stretch")
        ui.legend_markdown(det["class_map"], det["valid"])
    st.caption(f"Detail: {summary['changed_pixels']:,} pixels changed, "
               f"out of {summary['valid_pixels']:,} clear pixels in total. "
               f"{summary['masked_percent']:.1f}% of the area could not be compared "
               "because of cloud or shadow.")
    c1, c2, c3 = st.columns(3)
    for col, step, label in ((c1, "Statistics", "See the full numbers"),
                             (c2, "Viewer", "Open the map viewer"),
                             (c3, "Report", "Create the PDF report")):
        with col:
            if st.button(label, type="primary", width="stretch",
                         key=f"home_go_{step}"):
                st.switch_page(ui.STEP_PAGES[step])


def home():
    ui.init_state(); ui.inject_css(); ui.sidebar_stepper(); ui.show_notice()
    meta = st.session_state["meta"]
    st.markdown(
        '<div class="scd-hero">'
        '<h1>Satellite Image Change Detection</h1>'
        '<p>I built this for my Digital Image Processing project. It takes two '
        'satellite images of the same place from different years and works out '
        'what changed in between — new buildings, water going up or down, '
        'vegetation loss, that sort of thing. If you just want to see it run, '
        'pick one of the sample areas below.</p></div>',
        unsafe_allow_html=True)
    ui.theme_buttons()

    st.markdown("## How to use it")
    st.markdown(
        "The quickest way is a sample area. Press its button and the whole "
        "thing runs on its own — cleaning, aligning, comparing, the lot. "
        "The first click takes a bit longer because the satellite images "
        "have to download; after that it is quicker.\n\n"
        "If you have your own images, use **1 · Upload Images** in the left "
        "menu and go step by step. The default settings are fine for most "
        "cases, so leave the advanced options alone unless a result looks "
        "wrong and you want to see why.")

    ui.render_sample_cards(key_prefix="home")

    summary = st.session_state.get("pipeline_summary")
    if summary:
        _result_view(summary)
    elif st.session_state.get("inputs"):
        inputs = st.session_state["inputs"]
        label = (inputs.get("sample") or {}).get("title") or "Your uploaded images"
        st.info(f"**{label}** has been loaded "
                f"({inputs['t1']['date']} → {inputs['t2']['date']}). "
                "Press this button to create the result:")
        if st.button("Run all the steps and show the result", type="primary"):
            try:
                with st.spinner("Comparing the images… please wait a moment"):
                    st.session_state["pipeline_summary"] = ui.run_full_pipeline()
                st.rerun()
            except Exception as exc:
                ui.friendly_error("Creating the result", exc)

    st.markdown("## Using your own images")
    st.markdown("Open **1 · Upload Images** from the left menu and upload the "
                "earlier and later image there. GeoTIFF works best because it "
                "carries the band information; plain JPG/PNG also works, but "
                "then the vegetation and water numbers are only rough.")
    if st.button("Upload your own images", width="content"):
        st.switch_page(ui.STEP_PAGES["Upload"])

    with st.expander("ℹ What is this project? (details for the teacher)"):
        st.markdown(
            "This system runs classical, explainable change detection on "
            "Sentinel-2 / Landsat satellite images: reflectance conversion, "
            "cloud masking (SCL/QA), registration, CVA magnitude + Otsu threshold, "
            "NDVI (vegetation), NDBI (built-up area) and MNDWI (water) indices, statistics "
            "in hectares, and a PDF report. On the OSCD benchmark it scored "
            "**F1 0.4204, IoU 0.2661** on the test set, which is about what "
            "classical thresholding gets — it is not a deep learning model. "
            "The sample numbers come from real scenes I downloaded, not from "
            "made-up data.\n\n"
            "Data sources: Copernicus Sentinel-2 (modified Copernicus Sentinel data), "
            "USGS Landsat, OSCD benchmark (Daudt et al. 2018).")
        st.markdown("**9 steps:** " + " → ".join(ui.STEP_LABELS[s] for s in ui.STEPS))
    with st.expander("Project details and settings"):
        c1, c2 = st.columns(2)
        with c1:
            meta["author"] = st.text_input("Student name", meta.get("author", ""))
            meta["institution"] = st.text_input("University", meta.get("institution", ""))
        with c2:
            meta["supervisor"] = st.text_input("Supervisor name",
                                               meta.get("supervisor", ""))
            meta["version"] = st.text_input("Version", meta.get("version", "1.0"))
        st.caption(f"{meta.get('author','')} · {meta.get('institution','')} · "
                   f"Supervisor: {meta.get('supervisor') or '(not entered yet)'} · "
                   f"{datetime.date.today().isoformat()}")
        uploaded = st.file_uploader("Load saved settings (JSON)", type=["json"])
        if uploaded is not None:
            try:
                ui.load_params_json(uploaded.getvalue())
                st.success("Settings have been loaded.")
            except Exception as e:
                ui.friendly_error("Loading settings", e)
        st.download_button("Save settings (JSON)", ui.params_json_bytes(),
                           file_name="session-parameters.json",
                           mime="application/json")


pages = [st.Page(home, title="Home", default=True),
         st.Page("pages/1_Upload.py", title="1 Upload Images"),
         st.Page("pages/2_Preprocess.py", title="2 Clean Images"),
         st.Page("pages/3_Register.py", title="3 Align Images"),
         st.Page("pages/4_Enhance.py", title="4 Enhance Photos"),
         st.Page("pages/5_Detect_Change.py", title="5 Find Changes"),
         st.Page("pages/6_Analysis.py", title="6 Analysis"),
         st.Page("pages/7_Statistics.py", title="7 Results"),
         st.Page("pages/8_Viewer.py", title="8 Map Viewer"),
         st.Page("pages/9_Report.py", title="9 PDF Report")]
st.navigation(pages).run()
