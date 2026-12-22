"""Page 7 - Statistics (Feature 10, Ch.5.10 / 8.9 / 10)."""
import numpy as np
import pandas as pd
import streamlit as st

import core
import ui_common as ui

ui.page_setup("7 · Statistics", "Areas, percentages, components and ground-truth evaluation.",
              step="Statistics")
det = st.session_state.get("detection")
aligned = ui.aligned_data()
if not det or not aligned or not st.session_state.get("inputs"):
    ui.empty_state("No detection results yet",
                   "Statistics summarise the change map. Run Detect Change first — "
                   "or load a sample area below and run the full pipeline.",
                   next_step="Detect Change")
    st.stop()
b1, b2, valid, names = aligned
mag, binary, cls, t = det["mag"], det["binary"], det["class_map"], det["threshold"]
stats = det["stats"]
if int(valid.sum()) == 0:
    st.error("No valid pixels: statistics are not defined. Choose another date/scene.")
    st.stop()

cols = st.columns(5)
cols[0].metric("Valid pixels", f"{stats['valid_pixels']:,}")
cols[1].metric("Changed pixels", f"{stats['changed_pixels']:,}")
cols[2].metric("Area changed (%)", ui.fmt_pct(stats["percent_change"]))
cols[3].metric("Change area (ha)", f"{stats['changed_area_ha']:.2f}")
cols[4].metric("Change area (km²)", f"{stats['changed_area_km2']:.4f}")
if stats["changed_pixels"] == 0:
    st.info("Zero changed pixels at the current threshold - a valid result, shown as 0.")

st.subheader("Change by class")
ui.legend_markdown(cls, valid)
df = pd.DataFrame(det["class_rows"], columns=["Class", "Pixels", "Area (ha)", "% of valid"])
df["Class"] = df["Class"].map(lambda n: ui.CLASS_PLAIN.get(
    [k for k, v in core.CLASS_NAMES.items() if v == n][0], n) + f" ({n})"
    if n in core.CLASS_NAMES.values() else n)
df["Pixels"] = df["Pixels"].map(lambda v: f"{v:,}")
df["Area (ha)"] = df["Area (ha)"].map(lambda v: f"{v:.2f}")
df["% of valid"] = df["% of valid"].map(lambda v: "not defined" if v is None else f"{v:.2f}")
st.dataframe(df, width="stretch", hide_index=True)
import plotly.graph_objects as _go
_rows = [r for r in det["class_rows"]]
_fig = _go.Figure(_go.Bar(
    x=[r[0] for r in _rows], y=[r[2] for r in _rows],
    marker_color=[core.CLASS_COLORS.get(i + 1, ui.PALETTE["primary"])
                  for i in range(len(_rows))],
    text=[f"{r[2]:.2f} ha" for r in _rows], textposition="outside"))
_fig.update_layout(title="Change by class (hectares)", height=320,
                   paper_bgcolor=ui.PALETTE["surface"], plot_bgcolor=ui.PALETTE["surface"],
                   font_color=ui.PALETTE["text"], yaxis_title="Area (ha)")
st.plotly_chart(_fig, width="stretch", key="7_Statistics_class_bar")
st.download_button("📥 Download statistics (CSV)",
                   pd.DataFrame(det["class_rows"],
                                columns=["Class", "Pixels", "Area (ha)", "% of valid"]
                                ).to_csv(index=False).encode(),
                   "class_statistics.csv", "text/csv")

ms = core.magnitude_stats(mag, valid, t)
ncomp, largest = core.component_stats(binary)
c1, c2, c3, c4 = st.columns(4)
c1.metric("Magnitude mean", f"{ms['mean']:.4f}" if ms["mean"] is not None else "not defined")
c2.metric("Magnitude std", f"{ms['std']:.4f}" if ms["std"] is not None else "not defined")
c3.metric("Threshold t", f"{t:.4f}")
_pix_ha = det.get("pix_area", 100.0) / 1e4
c4.metric("Change components", f"{ncomp:,}",
          delta=f"largest {largest:,} px ({largest * _pix_ha:.2f} ha)",
          delta_color="off")

st.subheader("Index averages — NDVI / NDBI / MNDWI")
m1, m2 = core.index_means({k: np.where(valid, v, np.nan) for k, v in b1.items()}), \
         core.index_means({k: np.where(valid, v, np.nan) for k, v in b2.items()})
rows = [{"Index": k, "Mean T1": None if m1.get(k) is None else round(m1[k], 4),
         "Mean T2": None if m2.get(k) is None else round(m2[k], 4)}
        for k in sorted(set(m1) | set(m2))]
if rows:
    st.table(rows)
else:
    st.caption("No spectral indices available (RGB-only input).")

import plotly.graph_objects as go
v = mag[valid & np.isfinite(mag)]
fig = go.Figure(go.Histogram(x=v[::max(1, v.size//30000)] if v.size else v, nbinsx=80,
                             marker_color=ui.PALETTE["primary"]))
fig.add_vline(x=t, line_color="#D55E00", line_width=2, annotation_text=f"t = {t:.4f}")
fig.update_layout(title="Change magnitude histogram (red line = threshold)", height=320,
                  paper_bgcolor=ui.PALETTE["surface"], plot_bgcolor=ui.PALETTE["surface"],
                  font_color=ui.PALETTE["text"], xaxis_title="Magnitude", yaxis_title="Pixels")
st.plotly_chart(fig, width="stretch", key="7_Statistics_chart_1")

st.subheader("Spatial distribution of change")
grid = core.grid_change_percent(binary, valid, 4, 4)
import plotly.express as px
fig = px.imshow(grid, text_auto=".1f", color_continuous_scale="viridis",
                labels={"x": "Column block", "y": "Row block",
                        "color": "% changed"},
                title="% changed within valid pixels")
fig.update_layout(paper_bgcolor=ui.PALETTE["surface"], font_color=ui.PALETTE["text"])
st.plotly_chart(fig, width="stretch", key="7_Statistics_chart_2")

# Ground-truth evaluation (only if supplied)
inputs = st.session_state["inputs"]
gt_path = (inputs.get("t2") or {}).get("gt_path")
if gt_path:
    st.subheader("Ground-truth evaluation")
    try:
        gt_raw, _, _ = core.read_raw(gt_path)
        truth = gt_raw[0] > 0
        if truth.shape != binary.shape:
            import cv2
            truth = cv2.resize(truth.astype("uint8"), (binary.shape[1], binary.shape[0]),
                               interpolation=cv2.INTER_NEAREST).astype(bool)
            st.caption("Ground truth resampled (nearest) to the analysis grid.")
        ev = core.evaluate(binary, truth, valid)
        st.session_state["evaluation"] = ev
        st.table([{"": "Predicted change", "Actual change": ev["tp"],
                   "Actual no-change": ev["fp"]},
                  {"": "Predicted no-change", "Actual change": ev["fn"],
                   "Actual no-change": ev["tn"]}])
        cols = st.columns(6)
        for col, label, key in zip(cols, ("Precision", "Recall", "F1", "IoU", "OA", "Kappa"),
                                   ("precision", "recall", "f1", "iou", "oa", "kappa")):
            col.metric(label, f"{ev[key]:.4f}")
        st.warning("Overall Accuracy (OA) is misleading when change is rare: predicting "
                   "'no change' everywhere can score high OA. Report F1 and IoU as the "
                   "headline metrics, never OA alone.")
    except Exception as e:
        ui.friendly_error("Ground-truth evaluation", e)
else:
    st.caption("Upload a ground-truth change mask on the Upload page to enable "
               "Precision / Recall / F1 / IoU / OA / Kappa evaluation here.")

st.session_state["statistics"] = {"stats": stats, "magnitude": ms,
                                  "components": ncomp, "largest": largest,
                                  "index_means_t1": m1, "index_means_t2": m2}
ui.mark_done("Statistics")

ui.next_step_button("Statistics")
