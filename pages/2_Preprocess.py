"""Page 2 - Preprocess (Feature 2, Ch.5.2 / 8.4). Golden rule: analysis float32
reflectance with NaN invalid; display uint8 kept separate."""
import numpy as np
import streamlit as st

import core
import ui_common as ui

ui.page_setup("2 · Preprocess", "Reflectance conversion, valid-pixel masks, denoise, "
                                "radiometric normalisation.", step="Preprocess")
if not ui.require("inputs", "upload",
                  "First choose a sample area on the Home page, or upload your own images.",
                  next_step="Upload"):
    st.stop()
inputs = st.session_state["inputs"]
sensor = st.session_state.get("sensor", "Sentinel-2 L2A")
names = ui.band_names_for(sensor)
mapping = inputs.get("mapping") or {n: i + 1 for i, n in enumerate(names)}
boa = inputs.get("boa_offset", 0)
params = st.session_state["params"]

with st.expander("⚙️ Advanced settings (leave unchanged unless needed)"):
    c1, c2, c3 = st.columns(3)
    denoise = c1.selectbox("Denoise", ["median", "gaussian", "none"], index=0,
                           help="Median 3x3 removes isolated bad pixels while keeping edges. "
                                "Masking happens first so cloud values cannot bleed into neighbours.")
    median_kernel = c2.selectbox("Median kernel", [3, 5],
                                 index=0 if params.get("median_kernel", 3) == 3 else 1)
    sigma = c3.slider("Gaussian sigma", 0.8, 1.5, float(params.get("gaussian_sigma", 1.0)), 0.05)
    c4, c5, c6 = st.columns(3)
    mask_snow = c4.toggle("Mask snow/ice", value=bool(params.get("mask_snow", True)))
    hist_default = sensor == "Generic RGB"
    hist_match = c5.toggle("Histogram matching T2 -> T1", value=hist_default,
                           help="Default OFF for surface reflectance (matching can erase genuine "
                                "large-area change); ON for Generic RGB.")
    masked_warn = c6.slider("Masked-share warning (%)", 5, 60,
                            int(params.get("masked_warning", 30)))
st.caption("Reflectance: Sentinel-2 (DN + BOA offset)/10000 · Landsat DN x 0.0000275 - 0.2 "
           "(fill 0 = NaN) · Generic RGB value/255 (not physical reflectance). "
           "Display stretch 2-98% is display-only.")

if st.button("🧹 Clean the images", type="primary"):
    try:
        with st.spinner("Converting to reflectance and building valid masks…"):
            params.update({"median_kernel": median_kernel, "gaussian_sigma": sigma,
                           "mask_snow": mask_snow, "masked_warning": masked_warn})
            ui.run_preprocess(st.session_state, params, denoise=denoise,
                              hist_match=hist_match)
            ui.invalidate_from("Preprocess")
            ui.mark_done("Preprocess")
        st.success("✅ Images cleaned. Now press Next step below.")
    except Exception as e:
        ui.friendly_error("Preprocessing", e)

pre = st.session_state.get("preprocess")
if pre:
    valid = pre["valid"]
    st.subheader("How much was clear, and how much was cloud/shadow? (%)")
    rows = []
    for label, br in (("T1", pre["breakdown1"]), ("T2", pre["breakdown2"])):
        rows.append({"Date": label, "Nodata": round(br["nodata"], 2),
                     "Cloud": round(br["cloud"], 2), "Shadow": round(br["shadow"], 2),
                     "Snow": round(br["snow"], 2), "Valid": round(br["valid"], 2)})
    rows.append({"Date": "Combined valid (T1 AND T2)", "Nodata": None, "Cloud": None,
                 "Shadow": None, "Snow": None, "Valid": round(100.0*float(valid.mean()), 2)})
    st.table(rows)
    if pre["masked_percent"] > masked_warn:
        st.warning(f"{pre['masked_percent']:.1f}% of pixels are masked, above the "
                   f"{masked_warn}% warning level. Consider a clearer scene.")
    if not any(pre["mask_used"]):
        st.warning("No SCL/QA mask supplied: only nodata masking was applied, "
                   "clouds are NOT removed.")
    if valid.sum() == 0:
        st.error("No valid pixels: every pixel is masked. Choose another date/scene.")
    tabs = st.tabs(["Cleaned images", "Before / after comparison"])
    with tabs[0]:
        c1, c2 = st.columns(2)
        c1.image(core.downsample_display(ui.display_rgb(pre["bands1"]), 700),
                 caption="T1 display copy (2-98% stretch, display only)", width="stretch")
        c2.image(core.downsample_display(ui.display_rgb(pre["bands2"]), 700),
                 caption="T2 display copy (2-98% stretch, display only)", width="stretch")
    with tabs[1]:
        if pre.get("before2") is not None:
            after2 = core.downsample_display(ui.display_rgb(pre["bands2"]), 900)
            before2 = pre["before2"]
            h = min(before2.shape[0], after2.shape[0]); w = min(before2.shape[1], after2.shape[1])
            alpha = st.slider("Blend T2 before → after preprocessing", 0.0, 1.0, 0.5, 0.05)
            st.image(ui.blend(before2[:h, :w], after2[:h, :w], alpha),
                     caption="T2 before (reflectance, masked) → after (denoise/normalisation)",
                     width="stretch")
        else:
            st.caption("Before/after preview unavailable for this input.")
    st.subheader("Technical graphs (for the teacher)")
    import plotly.graph_objects as go
    for n in pre["names"]:
        fig = go.Figure()
        for label, bands in (("T1 after", pre["bands1"]), ("T2 after", pre["bands2"])):
            v = bands[n][np.isfinite(bands[n])]
            if v.size:
                fig.add_trace(go.Histogram(x=v[::max(1, v.size//20000)], name=label,
                                           opacity=0.6, nbinsx=60))
        for label, key in (("T1 before", "t1"), ("T2 before", "t2")):
            v = (pre.get("hist_before") or {}).get(key, {}).get(n)
            if v is not None and len(v):
                fig.add_trace(go.Histogram(x=v, name=label, opacity=0.35, nbinsx=60))
        fig.update_layout(title=f"Band {n}", barmode="overlay", height=260,
                          paper_bgcolor=ui.PALETTE["surface"],
                          plot_bgcolor=ui.PALETTE["surface"],
                          font_color=ui.PALETTE["text"])
        st.plotly_chart(fig, width="stretch", key=f"pre_hist_{n}")
    st.subheader("What was cleaned — log")
    for line in pre["log"]:
        st.markdown(f"- {line}")

ui.next_step_button("Preprocess")
