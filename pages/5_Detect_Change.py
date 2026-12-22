"""Page 5 - Detect Change (Features 5+6, Ch.5.5/5.6 / 8.7)."""
import io

import numpy as np
import pandas as pd
import streamlit as st
from PIL import Image

import core
import ui_common as ui
from core.report import figure_class_map, figure_histogram

ui.page_setup("5 · Detect Change", "Change magnitude, thresholding, cleaning and the change map.",
              step="Detect Change")
aligned = ui.aligned_data()
if not aligned or not st.session_state.get("inputs"):
    ui.empty_state("No aligned data yet",
                   "Detection needs aligned T1/T2 reflectance. Run Upload → Preprocess → "
                   "Register first, or load a sample area and run the full pipeline.",
                   next_step="Register")
    st.stop()
b1, b2, valid, names = aligned
params = st.session_state["params"]
inputs = st.session_state["inputs"]
sensor = st.session_state.get("sensor", "")
rgb_only = sensor == "Generic RGB" or "nir" not in b1

with st.expander("⚙️ Advanced settings (leave unchanged unless needed)"):
    method = st.selectbox("Detection method",
                          ["CVA (change vector analysis)", "Single-band/index differencing", "Ratio"],
                          index=0)
    default_bands = [n for n in ("blue", "green", "red", "nir", "swir1") if n in b1] \
        if not rgb_only else [n for n in ("red", "green", "blue") if n in b1]
    selected = []
    st.markdown("Bands used (CVA):")
    cols = st.columns(max(1, len(names)))
    for i, n in enumerate(names):
        if cols[i].checkbox(n, value=n in default_bands, key=f"band_{n}"):
            selected.append(n)
    diff_source = None
    if method != "CVA (change vector analysis)":
        options = names + ([x for x in ("NDVI", "MNDWI", "NDBI", "NDWI")
                            if (x == "NDVI" and "nir" in b1) or (x == "MNDWI" and "swir1" in b1)
                            or (x == "NDBI" and "swir1" in b1) or (x == "NDWI" and "nir" in b1)])
        diff_source = st.selectbox("Band / index to difference", options)

    c1, c2, c3 = st.columns(3)
    thr_method_label = c1.selectbox("Threshold method", ["Otsu", "Mean + k·sigma", "Manual"], index=0,
                                    help="Otsu separates the magnitude histogram into two groups "
                                         "automatically; mean + k·sigma and manual suit scenes "
                                         "where true change is a tiny fraction of the image.")
    k_val = c2.slider("k (mean + k·sigma)", 0.5, 4.0, float(params.get("k", 2.0)), 0.1,
                      help="Higher k = fewer pixels flagged as changed.")
    manual = c3.number_input("Manual threshold", min_value=0.0, value=0.2, step=0.01)
    c4, c5 = st.columns(2)
    morph = c4.selectbox("Morphology kernel", [3, 5],
                         index=0 if params.get("morph_kernel", 3) == 3 else 1)
    min_obj = c5.slider("Minimum object size (px)", 1, 100, int(params.get("min_object", 5)))
    st.caption("Sensitivity: classical thresholding is sensitive to the threshold. Try Otsu, "
               "mean + k·sigma and manual values, compare the flagged %, and report the final "
               "parameters. Tune on OSCD training cities only, never on the test set.")

def index_array(bands, name):
    if name == "NDVI": return core.ndvi(bands["nir"], bands["red"])
    if name == "NDWI": return core.ndwi(bands["green"], bands["nir"])
    if name == "MNDWI": return core.mndwi(bands["green"], bands["swir1"])
    if name == "NDBI": return core.ndbi(bands["swir1"], bands["nir"])
    return bands[name]

if st.button("🔍 Detect change", type="primary"):
    try:
        if not selected and method.startswith("CVA"):
            raise ValueError("Select at least one band for CVA.")
        with st.spinner("Computing change magnitude and threshold…"):
            if method.startswith("CVA"):
                s1 = ui.stack_from_bands(b1, selected); s2 = ui.stack_from_bands(b2, selected)
                mag, mvalid = core.change_magnitude(s1, s2)
            elif method.startswith("Single"):
                mag, mvalid = core.difference_magnitude(index_array(b1, diff_source),
                                                        index_array(b2, diff_source))
            else:
                mag, mvalid = core.ratio_magnitude(index_array(b1, diff_source),
                                                   index_array(b2, diff_source))
            mvalid = mvalid & valid
            if int(mvalid.sum()) == 0:
                raise ValueError("No valid pixels: every pixel is masked. Choose another date/scene.")
            thr_key = {"Otsu": "otsu", "Mean + k·sigma": "meank", "Manual": "manual"}[thr_method_label]
            raw_mask, t = core.threshold_change(mag, mvalid, method=thr_key, k=k_val,
                                                manual=manual)
            binary = core.clean_mask(raw_mask, min_pixels=min_obj, ksize=morph) & mvalid
            if rgb_only:
                cls = np.zeros(mag.shape, "uint8")
                cls[binary] = 6  # other change only; no spectral classes without NIR/SWIR
            else:
                cls = core.classify_changes(b1, b2, mvalid,
                                            d_ndvi=params.get("d_ndvi", 0.2),
                                            veg_thr=params.get("veg_thr", 0.3),
                                            ndbi_thr=params.get("ndbi_thr", 0.0),
                                            ndvi_cap=params.get("ndvi_cap", 0.2),
                                            water_thr=params.get("water_thr", 0.0))
                cls = core.add_other_change(cls, binary, mvalid)
                # Class map partitions the flagged change (Feature 6); full
                # spectral gain/loss areas are on the Analysis page.
                cls = np.where(binary, cls, 0).astype("uint8")
            pix_area, area_note = ui.pixel_area_or_default(inputs["t1"]["profile"])
            stats = core.change_stats(binary, mvalid, pix_area)
            class_rows = core.class_area_table(cls, mvalid, pix_area)
            st.session_state["detection"] = {
                "mag": mag, "valid": mvalid, "threshold": t, "binary": binary,
                "class_map": cls, "stats": stats, "class_rows": class_rows,
                "pix_area": pix_area, "area_note": area_note,
                "params": {"method": method, "bands": selected, "diff_source": diff_source,
                           "threshold_method": thr_key, "k": k_val, "manual": manual,
                           "morph_kernel": morph, "min_object": min_obj}}
            params.update({"k": k_val, "morph_kernel": morph, "min_object": min_obj,
                           "threshold_method": thr_key})
            ui.invalidate_from("Detect Change")
            ui.mark_done("Detect Change")
        st.success("✅ Change detected! View the map below, then press Next step.")
    except Exception as e:
        ui.friendly_error("Change detection", e)

det = st.session_state.get("detection")
if det:
    mag, mvalid, binary, cls, t = det["mag"], det["valid"], det["binary"], det["class_map"], det["threshold"]
    flagged = 100.0 * float(binary.sum()) / max(int(mvalid.sum()), 1)
    c1, c2, c3 = st.columns(3)
    c1.metric("Threshold value", f"{t:.4f}")
    c2.metric("Area changed (%)", f"{flagged:.2f}%")
    c3.metric("Changed pixels", f"{int(binary.sum()):,}")
    if int(binary.sum()) == 0:
        st.info("Zero changed pixels at this threshold. This is a valid result; "
                "try a lower threshold only if you expect real change.")
    if det.get("area_note"):
        st.warning(det["area_note"])

    enh = st.session_state.get("enhance") or {}
    base_rgb = enh.get("rgb2") if enh.get("rgb2") is not None and enh["rgb2"].shape[:2] == cls.shape \
        else ui.display_rgb(b2)
    opacity = st.slider("Overlay opacity (%)", 0, 100,
                        int(params.get("overlay_opacity", 70))) / 100.0
    params["overlay_opacity"] = int(opacity * 100)
    st.markdown("Show classes:")
    visible = set()
    cols = st.columns(6)
    for i, cid in enumerate(sorted(core.CLASS_COLORS)):
        if cols[i].checkbox(core.CLASS_NAMES[cid], value=True, key=f"cls_{cid}"):
            visible.add(cid)
    ui.legend_markdown(cls, mvalid)

    tabs = st.tabs(["Change magnitude", "Changed area only", "Colour change map", "Heat map"])
    mag8 = core.to_uint8(np.where(mvalid, mag, np.nan), 2, 98)
    with tabs[0]:
        c1, c2 = st.columns(2)
        c1.image(core.downsample_display(mag8, 800), caption="Change magnitude",
                 width="stretch")
        c2.image(core.downsample_display((binary * 255).astype("uint8"), 800),
                 caption="Binary change mask (cleaned)", width="stretch")
        import plotly.graph_objects as go
        v = mag[mvalid & np.isfinite(mag)]
        fig = go.Figure(go.Histogram(x=v[::max(1, v.size//30000)] if v.size else v,
                                     nbinsx=80, marker_color=ui.PALETTE["primary"]))
        fig.add_vline(x=t, line_color="#D55E00", line_width=2,
                      annotation_text=f"t = {t:.4f} ({flagged:.2f}% flagged)")
        fig.update_layout(title="Magnitude histogram with threshold", height=320,
                          paper_bgcolor=ui.PALETTE["surface"],
                          plot_bgcolor=ui.PALETTE["surface"], font_color=ui.PALETTE["text"],
                          xaxis_title="Magnitude", yaxis_title="Pixels")
        st.plotly_chart(fig, width="stretch", key="5_Detect_Change_chart_1")
    with tabs[1]:
        st.image(core.downsample_display((binary * 255).astype("uint8"), 900),
                 caption="Binary change mask", width="stretch")
    with tabs[2]:
        overlay = core.overlay_classes(base_rgb, cls, opacity, visible)
        st.image(core.downsample_display(overlay, 900),
                 caption="Class map overlaid on T2", width="stretch")
        ui.legend_markdown(cls, mvalid)
    with tabs[3]:
        import plotly.express as px
        small = core.downsample_display(np.where(mvalid, mag, np.nan).astype("float32"), 900)
        fig = px.imshow(small, color_continuous_scale="viridis",
                        title="Change magnitude heat map")
        fig.update_layout(paper_bgcolor=ui.PALETTE["surface"], font_color=ui.PALETTE["text"])
        st.plotly_chart(fig, width="stretch", key="5_Detect_Change_chart_2")

    st.subheader("Download the map")
    csv_df = pd.DataFrame(det["class_rows"],
                          columns=["Class", "Pixels", "Area (ha)", "% of valid"])
    e1, e2, e3, e4 = st.columns(4)
    e1.download_button("Change map PNG (200 dpi, legend)",
                       figure_class_map(cls, base_rgb, opacity,
                                        f"Change map {inputs['t1']['date']} to {inputs['t2']['date']}"),
                       "change_map.png", "image/png")
    try:
        e2.download_button("Class map GeoTIFF (uint8)",
                           core.geotiff_bytes(cls, inputs["t1"]["profile"]),
                           "change_classes.tif", "image/tiff")
    except Exception as e:
        e2.caption(f"GeoTIFF unavailable: {e}")
    e3.download_button("Change shapes GeoJSON",
                       core.geojson_bytes(binary, inputs["t1"]["profile"], cls),
                       "change_shapes.geojson", "application/geo+json")
    e4.download_button("Class statistics CSV", csv_df.to_csv(index=False).encode(),
                       "class_statistics.csv", "text/csv")
    st.dataframe(csv_df, width="stretch", hide_index=True)
    st.caption("The class map partitions the binary-flagged change by spectral rule "
               "(NDVI/NDBI/MNDWI); 'Other change' is flagged change no rule explains, "
               "so class areas sum to the changed area. Full gain/loss areas "
               "(independent of this threshold) are on the Analysis page.")
    with st.expander("Sensitivity analysis — how much does the threshold choice matter? (Ch.10.3)"):
        rows = []
        v = mag[mvalid & np.isfinite(mag)]
        for kk in (1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0):
            tt = float(v.mean() + kk * v.std()) if v.size else float("nan")
            rows.append({"Method": f"mean + {kk:g}·sigma", "Threshold t": round(tt, 4),
                         "Flagged % (raw)": round(100.0 * float((mag > tt)[mvalid].mean()), 2)
                         if int(mvalid.sum()) else None})
        try:
            _raw, t_otsu = core.threshold_change(mag, mvalid, method="otsu")
            rows.insert(0, {"Method": "Otsu (default)", "Threshold t": round(float(t_otsu), 4),
                            "Flagged % (raw)": round(100.0 * float(_raw[mvalid].mean()), 2)})
        except Exception:
            pass
        st.dataframe(rows, width="stretch", hide_index=True)
        st.caption("If flagged % swings wildly across this table, the result is "
                   "threshold-sensitive: say so in the report, show failure examples, "
                   "and fix parameters on OSCD training cities — never on the test set.")

ui.next_step_button("Detect Change")
