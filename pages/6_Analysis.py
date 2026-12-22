"""Page 6 - Analysis tabs Vegetation | Urban | Water (Features 7-9, Ch.5.7-5.9 / 8.8)."""
import numpy as np
import streamlit as st

import core
import ui_common as ui

ui.page_setup("6 · Analysis", "Vegetation, urban expansion and water-body change.",
              step="Analysis")
aligned = ui.aligned_data()
if not aligned or not st.session_state.get("inputs"):
    ui.empty_state("No aligned data yet",
                   "Index analysis needs aligned T1/T2 reflectance. Run Upload → "
                   "Preprocess → Register first, or load a sample area below.",
                   next_step="Register")
    st.stop()
b1, b2, valid, names = aligned
params = st.session_state["params"]
inputs = st.session_state["inputs"]
pix_area, area_note = ui.pixel_area_or_default(inputs["t1"]["profile"])
if area_note:
    st.warning(area_note)
rgb_only = "nir" not in b1
has_swir = "swir1" in b1
analysis = st.session_state.setdefault("analysis", {})

def panels(idx1, idx2, title, cmap_label="index"):
    import plotly.express as px
    diff = idx2 - idx1
    cols = st.columns(3)
    for col, arr, label in zip(cols, (idx1, idx2, diff),
                               (f"{title} — earlier image", f"{title} — later image", "Change (later − earlier)")):
        small = core.downsample_display(np.asarray(arr, "float32"), 700)
        fig = px.imshow(small, color_continuous_scale="RdYlGn", zmin=-1, zmax=1,
                        title=label)
        fig.update_layout(height=320, paper_bgcolor=ui.PALETTE["surface"],
                          font_color=ui.PALETTE["text"], coloraxis_colorbar_title=cmap_label)
        col.plotly_chart(fig, width="stretch", key=f"panel_{title}_{label}")
    return diff

def metric_cards(stats, gain_label="Gain", loss_label="Loss"):
    cols = st.columns(3) + st.columns(3)
    cols[0].metric("Earlier image (ha)", f"{stats['area_t1_ha']:.2f}")
    cols[1].metric("Later image (ha)", f"{stats['area_t2_ha']:.2f}")
    cols[2].metric(f"{gain_label} (ha)", f"{stats['gain_ha']:.2f}")
    cols[3].metric(f"{loss_label} (ha)", f"{stats['loss_ha']:.2f}")
    cols[4].metric("Net change (ha)", f"{stats['net_ha']:.2f}")
    rel = None
    if stats.get("area_t1_ha"):
        rel = 100.0 * (stats["area_t2_ha"] - stats["area_t1_ha"]) / stats["area_t1_ha"]
    cols[5].metric("Change from earlier image (%)", ui.fmt_pct(rel),
                   delta=f"net {ui.fmt_pct(stats['net_percent'])} of valid",
                   delta_color="off")

def bar_chart(stats, gain_color, loss_color, title):
    import plotly.graph_objects as go
    fig = go.Figure(go.Bar(
        x=["Area T1", "Area T2", "Gain", "Loss", "Net"],
        y=[stats["area_t1_ha"], stats["area_t2_ha"], stats["gain_ha"],
           stats["loss_ha"], stats["net_ha"]],
        marker_color=[ui.PALETTE["secondary"], ui.PALETTE["accent2"],
                      gain_color, loss_color, ui.PALETTE["primary"]],
        text=[f"{stats[k]:.2f} ha" for k in
              ("area_t1_ha", "area_t2_ha", "gain_ha", "loss_ha", "net_ha")],
        textposition="outside"))
    fig.update_layout(title=title, yaxis_title="Area (ha)", height=300,
                      paper_bgcolor=ui.PALETTE["surface"], plot_bgcolor=ui.PALETTE["surface"],
                      font_color=ui.PALETTE["text"])
    st.plotly_chart(fig, width="stretch", key=f"bar_{title}")

tabs = st.tabs(["🌿 Vegetation", "🏙 Urban", "💧 Water"])

with tabs[0]:
    if rgb_only:
        st.warning("Approximate mode (RGB only): ExG = 2G-R-B and VARI = (G-R)/(G+R-B). "
                   "These are not NDVI and must be labelled approximate in any report.")
        idx1 = core.vari(b1["green"], b1["red"], b1["blue"])
        idx2 = core.vari(b2["green"], b2["red"], b2["blue"])
        title = "VARI (approximate)"
    else:
        st.success("🌿 NDVI measures vegetation greenness. A higher NDVI means more vegetation. Formula: (NIR-Red)/(NIR+Red).")
        idx1 = core.ndvi(b1["nir"], b1["red"]); idx2 = core.ndvi(b2["nir"], b2["red"])
        title = "NDVI"
    c1, c2, c3 = st.columns(3)
    st.session_state.setdefault("veg_thr_slider", float(params.get("veg_thr", 0.3)))
    st.session_state.setdefault("d_ndvi_slider", float(params.get("d_ndvi", 0.2)))
    veg_thr = c1.slider("Vegetation threshold", 0.1, 0.6, step=0.01, key="veg_thr_slider",
                        help="NDVI above this counts as vegetated (default 0.3).")
    d_thr = c2.slider("dNDVI change threshold", 0.05, 0.5, step=0.01, key="d_ndvi_slider",
                      help="NDVI must move by more than this to count as gain/loss.")
    if c3.button("Reset vegetation thresholds"):
        st.session_state["veg_thr_slider"] = 0.3
        st.session_state["d_ndvi_slider"] = 0.2
        st.rerun()
    diff = panels(idx1, idx2, title)
    with np.errstate(invalid="ignore"):
        veg1, veg2 = idx1 > veg_thr, idx2 > veg_thr
        gain = (diff > d_thr) & (idx2 > veg_thr) & valid
        loss = (diff < -d_thr) & (idx1 > veg_thr) & valid
    stats = core.gain_loss_stats(veg1, veg2, valid, pix_area)
    stats["gain_pixels"] = int(gain.sum()); stats["loss_pixels"] = int(loss.sum())
    stats["gain_ha"] = gain.sum() * pix_area / 1e4; stats["loss_ha"] = loss.sum() * pix_area / 1e4
    stats["net_ha"] = stats["gain_ha"] - stats["loss_ha"]
    metric_cards(stats, "Vegetation increased", "Vegetation decreased")
    def _mean_where(idx, mask):
        v = idx[mask & valid & np.isfinite(idx)]
        return float(v.mean()) if v.size else float("nan")
    m1, m2 = _mean_where(idx1, valid), _mean_where(idx2, valid)
    vm1, vm2 = _mean_where(idx1, veg1), _mean_where(idx2, veg2)
    mc1, mc2 = st.columns(2)
    mc1.metric("Mean index T1 -> T2 (all valid)", f"{m1:.3f} -> {m2:.3f}")
    mc2.metric("Mean index inside vegetated mask T1 -> T2", f"{vm1:.3f} -> {vm2:.3f}")
    bar_chart(stats, core.CLASS_COLORS[1], core.CLASS_COLORS[2], "Vegetation gain / loss")
    import plotly.graph_objects as go
    d = diff[valid & np.isfinite(diff)]
    fig = go.Figure(go.Histogram(x=d[::max(1, d.size//30000)] if d.size else d, nbinsx=80,
                                 marker_color=core.CLASS_COLORS[1]))
    fig.add_vline(x=d_thr, line_color=core.CLASS_COLORS[1])
    fig.add_vline(x=-d_thr, line_color=core.CLASS_COLORS[2])
    fig.update_layout(title="dNDVI histogram with change thresholds", height=300,
                      xaxis_title="dNDVI", yaxis_title="Pixels",
                      paper_bgcolor=ui.PALETTE["surface"], plot_bgcolor=ui.PALETTE["surface"],
                      font_color=ui.PALETTE["text"])
    st.plotly_chart(fig, width="stretch", key="6_Analysis_chart_3")
    with st.expander("Technical detail"):
        st.markdown("NDVI (Tucker 1979) = (NIR-Red)/(NIR+Red). Vegetation gain: dNDVI > +0.2 "
                    "and NDVI(T2) > 0.3; loss: dNDVI < -0.2 and NDVI(T1) > 0.3 (defaults, "
                    "adjustable). Pitfalls: crop calendar/seasonality, saturation over dense "
                    "forest, soil background at low cover. RGB ExG/VARI are approximate only.")
    analysis["vegetation"] = {"stats": stats, "veg_thr": veg_thr, "d_ndvi": d_thr,
                              "mean_t1": float(m1), "mean_t2": float(m2), "mode": title}
    params.update({"veg_thr": veg_thr, "d_ndvi": d_thr})

with tabs[1]:
    if rgb_only or not has_swir:
        st.error("Urban analysis disabled: it requires SWIR1, NIR, red and green bands "
                 "(NDBI). RGB-only input has no SWIR/NIR, so built-up area cannot be "
                 "separated spectrally.")
        analysis["urban"] = {"disabled": "requires SWIR1/NIR/red/green"}
    else:
        st.success("NDBI mode: built-up = NDBI > threshold AND NDVI < cap AND MNDWI < 0.")
        use_bui = st.toggle("Use BUI (NDBI - NDVI) instead of NDBI", value=False)
        c1, c2, c3 = st.columns(3)
        st.session_state.setdefault("ndbi_thr_slider", float(params.get("ndbi_thr", 0.0)))
        st.session_state.setdefault("ndvi_cap_slider", float(params.get("ndvi_cap", 0.2)))
        ndbi_thr = c1.slider("NDBI/BUI threshold", -0.1, 0.2, step=0.01, key="ndbi_thr_slider")
        ndvi_cap = c2.slider("NDVI cap", 0.1, 0.4, step=0.01, key="ndvi_cap_slider",
                             help="Built-up pixels must also have NDVI below this cap, "
                                  "which removes most vegetated false positives.")
        if c3.button("Reset urban thresholds"):
            st.session_state["ndbi_thr_slider"] = 0.0
            st.session_state["ndvi_cap_slider"] = 0.2
            st.rerun()
        if use_bui:
            idx1 = core.bui(b1["swir1"], b1["nir"], b1["red"])
            idx2 = core.bui(b2["swir1"], b2["nir"], b2["red"])
            with np.errstate(invalid="ignore"):
                u1 = (idx1 > ndbi_thr) & (core.ndvi(b1["nir"], b1["red"]) < ndvi_cap)
                u2 = (idx2 > ndbi_thr) & (core.ndvi(b2["nir"], b2["red"]) < ndvi_cap)
            title = "BUI"
        else:
            idx1 = core.ndbi(b1["swir1"], b1["nir"]); idx2 = core.ndbi(b2["swir1"], b2["nir"])
            u1 = core.builtup_mask(b1["swir1"], b1["nir"], b1["red"], b1["green"], ndbi_thr, ndvi_cap)
            u2 = core.builtup_mask(b2["swir1"], b2["nir"], b2["red"], b2["green"], ndbi_thr, ndvi_cap)
            title = "NDBI"
        panels(idx1, idx2, title)
        stats = core.gain_loss_stats(u1, u2, valid, pix_area)
        metric_cards(stats, "Built-up area increased", "Built-up area decreased")
        bar_chart(stats, core.CLASS_COLORS[3], core.CLASS_COLORS[2], "Urban expansion / loss")
        with st.expander("Technical detail"):
            st.markdown("NDBI (Zha et al. 2003) = (SWIR1-NIR)/(SWIR1+NIR); "
                        "BUI (He et al. 2010) = NDBI - NDVI. **Bare-soil confusion:** NDBI "
                        "also fires on dry bare soil, especially in arid regions - check the "
                        "true-colour image before claiming urban expansion.")
        analysis["urban"] = {"stats": stats, "ndbi_thr": ndbi_thr, "ndvi_cap": ndvi_cap,
                             "mode": title}
        params.update({"ndbi_thr": ndbi_thr, "ndvi_cap": ndvi_cap})

with tabs[2]:
    if rgb_only:
        st.error("Water analysis disabled: it requires green + SWIR1 (MNDWI) or green + NIR "
                 "(NDWI). RGB-only input cannot separate water spectrally.")
        analysis["water"] = {"disabled": "requires green+SWIR1 or green+NIR"}
    else:
        if has_swir:
            st.success("MNDWI mode (default): MNDWI = (Green-SWIR1)/(Green+SWIR1), water > 0.")
            idx1 = core.mndwi(b1["green"], b1["swir1"]); idx2 = core.mndwi(b2["green"], b2["swir1"])
            title = "MNDWI"
        else:
            st.warning("No SWIR band: falling back to NDWI = (Green-NIR)/(Green+NIR).")
            idx1 = core.ndwi(b1["green"], b1["nir"]); idx2 = core.ndwi(b2["green"], b2["nir"])
            title = "NDWI"
        c1, c2, c3 = st.columns(3)
        thr_mode = c1.selectbox("Water threshold", ["Fixed", "Otsu", "Manual"], index=0)
        st.session_state.setdefault("water_thr_slider", float(params.get("water_thr", 0.0)))
        water_thr = c2.slider("Water index threshold", -0.3, 0.3, step=0.01,
                              key="water_thr_slider",
                              help="MNDWI/NDWI above this counts as water (default 0).")
        if c3.button("Reset water threshold"):
            st.session_state["water_thr_slider"] = 0.0
            st.rerun()
        if thr_mode == "Otsu":
            v = idx2[valid & np.isfinite(idx2)]
            if v.size and v.max() > v.min():
                from skimage.filters import threshold_otsu
                water_thr = float(threshold_otsu(v))
                st.info(f"Otsu threshold from T2 {title}: {water_thr:.3f}")
        panels(idx1, idx2, title)
        with np.errstate(invalid="ignore"):
            w1, w2 = idx1 > water_thr, idx2 > water_thr
        stats = core.gain_loss_stats(w1, w2, valid, pix_area)
        metric_cards(stats, "Water increased", "Water decreased")
        bar_chart(stats, core.CLASS_COLORS[4], core.CLASS_COLORS[5], "Water gain / loss")
        gain_mask = (~w1 & w2 & valid); loss_mask = (w1 & ~w2 & valid)
        st.markdown(f"Connected components: water-gain regions "
                    f"{core.component_stats(gain_mask)[0]}, water-loss regions "
                    f"{core.component_stats(loss_mask)[0]} (8-connectivity).")
        with st.expander("Technical detail"):
            st.markdown("MNDWI (Xu 2006) = (Green-SWIR1)/(Green+SWIR1); NDWI (McFeeters 1996) "
                        "= (Green-NIR)/(Green+NIR). Pitfalls: shadow can look like water in "
                        "MNDWI; turbid/shallow water and wet soil shift the threshold; "
                        "monsoon cloud hides floods from optical sensors.")
        analysis["water"] = {"stats": stats, "water_thr": water_thr, "mode": title}
        params.update({"water_thr": water_thr})

ui.mark_done("Analysis")
st.caption("Analysis thresholds feed the class map on the Detect page; re-run detection "
           "after changing them.")

ui.next_step_button("Analysis")
