"""Page 9 - Report (Feature 12, Ch.5.12 / 8.11 / 9)."""
import io
import json
import os
import zipfile

import numpy as np
import pandas as pd
import streamlit as st

import core
import ui_common as ui
from core.report import (build_report, compute_warnings, figure_bar, figure_class_map,
                         figure_histogram, figure_image, figure_index, figure_index_panels)

ui.page_setup("9 · Report", "Generate the PDF report and a ZIP of all outputs.", step="Report")
det = st.session_state.get("detection")
aligned = ui.aligned_data()
if not det or not aligned or not st.session_state.get("inputs"):
    ui.empty_state("No detection results yet",
                   "The report is built from measured results. Run the workflow through "
                   "Detect Change first — or load a sample area below and run the "
                   "full pipeline, then come back here.",
                   next_step="Detect Change")
    st.stop()
b1, b2, valid, names = aligned
inputs = st.session_state["inputs"]
meta_form = st.session_state["meta"]
pre = st.session_state.get("preprocess") or {}
reg = st.session_state.get("registration") or {}
analysis = st.session_state.get("analysis") or {}

st.subheader("Report details")
c1, c2 = st.columns(2)
title = c1.text_input("Title", meta_form.get("title", "Satellite Image Change Detection System"))
author = c1.text_input("Author", meta_form.get("author", ""))
institution = c1.text_input("Institution", meta_form.get("institution", ""))
supervisor = c2.text_input("Supervisor", meta_form.get("supervisor", ""))
study_area = c2.text_input("Study area", meta_form.get("study_area", "") or
                           (inputs.get("sample") or {}).get("title", ""))
logo = c2.file_uploader("Logo (optional PNG/JPG)", type=["png", "jpg", "jpeg"])
logo_path = None
if logo is not None:
    logo_path, _ = ui.save_upload(logo, "logo")

SECTIONS = ["Cover", "Executive summary", "Input data", "Method and parameters",
            "Preprocessing and registration", "Images T1 and T2", "Change detection",
            "Change map", "Vegetation analysis", "Urban analysis", "Water analysis",
            "Statistics", "Interpretation and limitations", "Reproducibility"]
st.subheader("Report sections")
chosen = []
cols = st.columns(3)
for i, s in enumerate(SECTIONS):
    if cols[i % 3].checkbox(s, value=True, key=f"sec_{s}"):
        chosen.append(s)
st.caption(f"Estimated length: about {max(2, len(chosen))} pages "
           "(actual page count depends on figure sizes).")

sensor = st.session_state.get("sensor", "")
meta = {"title": title, "author": author, "institution": institution,
        "supervisor": supervisor, "study_area": study_area,
        "version": meta_form.get("version", "1.0"), "logo_path": logo_path,
        "sensor_t1": sensor, "sensor_t2": sensor,
        "date_t1": str(inputs["t1"]["date"]), "date_t2": str(inputs["t2"]["date"]),
        "sha256_t1": inputs["t1"]["sha256"], "sha256_t2": inputs["t2"]["sha256"],
        "masked_percent": pre.get("masked_percent"),
        "masked_warning": st.session_state["params"].get("masked_warning", 30),
        "attribution": (inputs.get("sample") or {}).get("attribution", ""),
        "rmse": (reg.get("metrics") or {}).get("rmse_px")
        if isinstance((reg.get("metrics") or {}).get("rmse_px"), (int, float)) else None,
        "rgb_only": "nir" not in b1,
        "overlap_percent": (inputs.get("overlap") * 100) if inputs.get("overlap") is not None else None}
try:
    meta["date_t1_obj"] = inputs["t1"]["date"]; meta["date_t2_obj"] = inputs["t2"]["date"]
    warnings = compute_warnings({**meta, "date_t1": inputs["t1"]["date"],
                                 "date_t2": inputs["t2"]["date"]})
except Exception:
    warnings = compute_warnings(meta)
st.subheader("Warnings")
if warnings:
    for w in warnings:
        st.warning(w)
else:
    st.success("No warnings triggered (masked share, registration RMSE, sensor/season "
               "checks all within limits).")

def build_figures():
    figs = {}
    enh = st.session_state.get("enhance") or {}
    rgb1 = enh.get("rgb1", ui.display_rgb(b1)); rgb2 = enh.get("rgb2", ui.display_rgb(b2))
    figs["t1"] = figure_image(core.downsample_display(rgb1, 1000), f"T1 {meta['date_t1']}")
    figs["t2"] = figure_image(core.downsample_display(rgb2, 1000), f"T2 {meta['date_t2']}")
    figs["checkerboard"] = figure_image(
        core.downsample_display(ui.checkerboard(rgb1, rgb2), 1000), "Checkerboard alignment")
    mag = det["mag"]
    figs["magnitude"] = figure_index(np.where(valid, mag, np.nan), "Change magnitude",
                                     cmap="viridis", vmin=0,
                                     vmax=float(np.nanpercentile(mag[valid], 98)) if valid.any() else 1,
                                     label="magnitude")
    v = mag[valid & np.isfinite(mag)]
    figs["magnitude_histogram"] = figure_histogram(v, det["threshold"],
                                                   "Magnitude histogram with threshold")
    figs["binary"] = figure_image(np.dstack([(det["binary"] * 255).astype("uint8")] * 3),
                                  "Binary change mask")
    figs["change_map"] = figure_class_map(det["class_map"], rgb2, 0.7,
                                          f"Change map {meta['date_t1']} to {meta['date_t2']}")
    grid = core.grid_change_percent(det["binary"], valid, 4, 4)
    figs["grid_heatmap"] = figure_index(grid, "4x4 grid % changed", cmap="viridis",
                                        vmin=0, vmax=float(np.nanmax(grid)) if np.isfinite(grid).any() else 1,
                                        label="% changed")
    # analysis figures: T1 | T2 | change panels on a shared scale (Ch.9)
    def idx_fig(key, fn, title_):
        try:
            figs[key] = figure_index_panels(
                core.downsample_display(fn(b1).astype("float32"), 700),
                core.downsample_display(fn(b2).astype("float32"), 700),
                title_, label=title_)
        except Exception:
            pass
    idx_fig("vegetation", lambda b: core.ndvi(b["nir"], b["red"]), "NDVI")
    idx_fig("urban", lambda b: core.ndbi(b["swir1"], b["nir"]), "NDBI")
    idx_fig("water", lambda b: core.mndwi(b["green"], b["swir1"]), "MNDWI")
    try:
        dndvi = core.ndvi(b2["nir"], b2["red"]) - core.ndvi(b1["nir"], b1["red"])
        figs["vegetation_histogram"] = figure_histogram(
            dndvi[valid & np.isfinite(dndvi)],
            st.session_state["params"].get("d_ndvi", 0.2),
            "dNDVI histogram (line = gain threshold; loss is symmetric)",
            xlabel="dNDVI")
    except Exception:
        pass
    for key, gain_c, loss_c in (("vegetation", 1, 2), ("urban", 3, 2), ("water", 4, 5)):
        st_ = (analysis.get(key) or {}).get("stats")
        if st_:
            figs[key + "_bar"] = figure_bar(
                ["Gain", "Loss", "Net"], [st_["gain_ha"], st_["loss_ha"], st_["net_ha"]],
                [core.CLASS_COLORS[gain_c], core.CLASS_COLORS[loss_c], "#3B82F6"],
                f"{key.title()} gain/loss (ha)")
    return figs

def parameters_dict():
    p = {}
    p.update({f"preprocess.{k}": v for k, v in (pre.get("params") or {}).items()})
    p.update({f"detection.{k}": v for k, v in (det.get("params") or {}).items()})
    p["threshold_value"] = round(float(det["threshold"]), 6)
    p["registration_method"] = reg.get("method", "not run")
    enh_p = (st.session_state.get("enhance") or {}).get("params") or {}
    p.update({f"enhance.{k}": v for k, v in enh_p.items()})
    sample = inputs.get("sample") or {}
    if sample:
        p["sample_area"] = sample.get("area_id", "")
        p["sample_expected_change"] = sample.get("expected_change", "")
    for key in ("vegetation", "urban", "water"):
        for k, v in (analysis.get(key) or {}).items():
            if k != "stats":
                p[f"analysis.{key}.{k}"] = v
    return {k: str(v) for k, v in p.items()}

def input_rows():
    def row(label, f1, f2):
        return [label, str(f1), str(f2)]
    m1, m2 = inputs["t1"]["meta"], inputs["t2"]["meta"]
    return [["Field", "T1", "T2"],
            row("Sensor", sensor, sensor),
            row("Product / file", inputs["t1"]["name"], inputs["t2"]["name"]),
            row("Date", inputs["t1"]["date"], inputs["t2"]["date"]),
            row("Product ID", inputs["t1"].get("product_id") or "(record in Dataset Register)",
                inputs["t2"].get("product_id") or "(record in Dataset Register)"),
            row("Tile / path-row", inputs["t1"].get("tile") or "(record in Dataset Register)",
                inputs["t2"].get("tile") or "(record in Dataset Register)"),
            row("Cloud % (product metadata)",
                inputs["t1"].get("cloud_percent") if inputs["t1"].get("cloud_percent") is not None else "n/a",
                inputs["t2"].get("cloud_percent") if inputs["t2"].get("cloud_percent") is not None else "n/a"),
            row("Size (px)", f"{m1['width']}x{m1['height']}", f"{m2['width']}x{m2['height']}"),
            row("Bands", m1["count"], m2["count"]),
            row("CRS", m1["crs"], m2["crs"]),
            row("Pixel size", m1["pixel_size_x"], m2["pixel_size_x"]),
            row("Masked % (this run)",
                round(100.0 - (pre.get("breakdown1") or {}).get("valid", 100.0), 2),
                round(100.0 - (pre.get("breakdown2") or {}).get("valid", 100.0), 2)),
            row("SHA-256 (first 12)", inputs["t1"]["sha256"][:12], inputs["t2"]["sha256"][:12])]

def make_zip_bytes():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("change_detection_report.pdf", st.session_state["report_pdf"])
        figs = build_figures()
        for name in ("change_map", "binary", "magnitude", "t1", "t2"):
            if figs.get(name):
                z.writestr(f"maps/{name}.png", figs[name])
        df = pd.DataFrame(det["class_rows"],
                          columns=["Class", "Pixels", "Area (ha)", "% of valid"])
        z.writestr("class_statistics.csv", df.to_csv(index=False))
        try:
            z.writestr("change_classes.tif",
                       core.geotiff_bytes(det["class_map"], inputs["t1"]["profile"]))
        except Exception:
            pass
        z.writestr("change_shapes.geojson",
                   core.geojson_bytes(det["binary"], inputs["t1"]["profile"],
                                      det["class_map"]))
        z.writestr("parameters.json",
                   json.dumps({"parameters": parameters_dict(), "meta":
                               {k: str(v) for k, v in meta.items() if k != "logo_path"},
                               "warnings": warnings}, indent=2))
    return buf.getvalue()

if st.button("📄 Generate PDF report", type="primary"):
    try:
        with st.spinner("Building figures and PDF (200 dpi)…"):
            out_dir = os.path.join(st.session_state["temp_dir"], "outputs")
            os.makedirs(out_dir, exist_ok=True)
            pdf_path = os.path.join(out_dir, "change_detection_report.pdf")
            masked_rows = [["Date", "Nodata %", "Cloud %", "Shadow %", "Snow %", "Valid %"]]
            for label, br in (("T1", pre.get("breakdown1") or {}),
                              ("T2", pre.get("breakdown2") or {})):
                masked_rows.append([label] + [f"{br.get(k, 0):.2f}" for k in
                                              ("nodata", "cloud", "shadow", "snow", "valid")])
            analysis_rows = {}
            for key in ("vegetation", "urban", "water"):
                st_ = (analysis.get(key) or {}).get("stats")
                if st_:
                    analysis_rows[key] = [["Measure", "Value"],
                                          ["Area T1 (ha)", f"{st_['area_t1_ha']:.2f}"],
                                          ["Area T2 (ha)", f"{st_['area_t2_ha']:.2f}"],
                                          ["Gain (ha)", f"{st_['gain_ha']:.2f}"],
                                          ["Loss (ha)", f"{st_['loss_ha']:.2f}"],
                                          ["Net (ha)", f"{st_['net_ha']:.2f}"]]
            build_report(pdf_path, meta, stats=det["stats"], class_rows=det["class_rows"],
                         figures=build_figures(), sections=set(chosen),
                         parameters=parameters_dict(), warnings=warnings,
                         evaluation=st.session_state.get("evaluation"),
                         input_rows=input_rows(), masked_rows=masked_rows,
                         registration={k: str(v) for k, v in (reg.get("metrics") or {}).items()
                                       if k != "H"},
                         analysis_rows=analysis_rows)
            with open(pdf_path, "rb") as f:
                st.session_state["report_pdf"] = f.read()
            st.session_state["report_zip"] = make_zip_bytes()
            meta_form.update({"title": title, "author": author, "institution": institution,
                              "supervisor": supervisor, "study_area": study_area})
            ui.mark_done("Report")
        st.success("✅ PDF report generated. Download it below.")
    except Exception as e:
        ui.friendly_error("Report generation", e)

if st.session_state.get("report_pdf"):
    st.download_button("📥 Download PDF report", st.session_state["report_pdf"],
                       "change_detection_report.pdf", "application/pdf", type="primary")

    st.download_button("📥 Download all outputs as ZIP (maps, statistics and report)",
                       st.session_state.get("report_zip") or make_zip_bytes(),
                       "change_detection_outputs.zip", "application/zip")

ui.next_step_button("Report")
