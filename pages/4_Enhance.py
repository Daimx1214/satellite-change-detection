"""Page 4 - Enhance (Feature 4, Ch.5.4 / 8.6). DISPLAY ONLY."""
import io

import numpy as np
import streamlit as st
from PIL import Image

import core
import ui_common as ui

ui.page_setup("4 · Enhance", "Display-only enhancement.", step="Enhance")
st.info("👀 This page only makes the image clearer to view. It does not change "
        "any result numbers — you may go straight to the next step.")
aligned = ui.aligned_data()
if not aligned:
    ui.empty_state("No preprocessed data yet",
                   "Enhancement works on the aligned display copies. Run Upload → "
                   "Preprocess → Register first, or load a sample area below.",
                   next_step="Preprocess")
    st.stop()
b1, b2, valid, names = aligned
params = st.session_state["params"]

composite_kind = st.selectbox("Composite", ["true-colour", "colour-infrared", "swir"],
                              format_func=lambda k: {"true-colour": "True-colour (R,G,B)",
                                                     "colour-infrared": "Colour-infrared (NIR,R,G)",
                                                     "swir": "SWIR (SWIR1,NIR,R) — B11/B8/B4"}[k])
if composite_kind == "colour-infrared" and "nir" not in b1:
    st.error("Colour-infrared needs a NIR band (not available for Generic RGB).")
if composite_kind == "swir" and "swir1" not in b1:
    st.error("SWIR composite needs a SWIR1 band (not available for Generic RGB).")
with st.expander("⚙️ Advanced settings — brightness, contrast, CLAHE"):
    c1, c2, c3 = st.columns(3)
    p_low = c1.slider("Percentile low", 0, 5, int(params.get("percentile_low", 2)))
    p_high = c2.slider("Percentile high", 95, 100, int(params.get("percentile_high", 98)))
    gamma = c3.slider("Gamma", 0.5, 2.0, float(params.get("gamma", 1.0)), 0.05)
    c4, c5, c6 = st.columns(3)
    brightness = c4.slider("Brightness", -50, 50, int(params.get("brightness", 0)))
    contrast = c5.slider("Contrast", 0.5, 2.0, float(params.get("contrast", 1.0)), 0.05)
    clahe_on = c6.toggle("CLAHE (LAB lightness)", value=False)
    c7, c8, c9 = st.columns(3)
    clahe_clip = c7.slider("CLAHE clip limit", 1.0, 5.0, float(params.get("clahe_clip", 2.0)), 0.1)
    clahe_tiles = c8.slider("CLAHE tile grid", 4, 16, int(params.get("clahe_tiles", 8)))
    unsharp_on = c9.toggle("Unsharp masking", value=False)
    c10, c11, c12 = st.columns(3)
    unsharp_radius = c10.slider("Unsharp radius", 0.5, 5.0, 1.0, 0.5)
    unsharp_amount = c11.slider("Unsharp amount", 0.0, 2.0, 0.5, 0.1)
    wb_on = c12.toggle("White balance (grey-world)", value=False)
st.caption("The same parameters are applied to both dates so the comparison stays fair.")

def make(bands):
    rgb = core.composite(bands, composite_kind, p_low, p_high)
    return core.enhance_rgb(rgb, gamma=gamma, brightness=brightness, contrast=contrast,
                            clahe=clahe_on, clahe_clip=clahe_clip, clahe_tiles=clahe_tiles,
                            unsharp_on=unsharp_on, unsharp_radius=unsharp_radius,
                            unsharp_amount=unsharp_amount, white_balance_on=wb_on)

try:
    rgb1, rgb2 = make(b1), make(b2)
except Exception as e:
    ui.friendly_error("Enhancement", e); st.stop()

view_tabs = st.tabs(["Earlier / later image", "Before / after comparison"])
with view_tabs[0]:
    col1, col2 = st.columns(2)
    col1.image(core.downsample_display(rgb1, 800), caption="T1 enhanced (display only)",
               width="stretch")
    col2.image(core.downsample_display(rgb2, 800), caption="T2 enhanced (display only)",
               width="stretch")
with view_tabs[1]:
    base2 = core.composite(b2, composite_kind, p_low, p_high)
    _a = st.slider("Blend T2 before → after enhancement", 0.0, 1.0, 0.5, 0.05)
    st.image(core.downsample_display(ui.blend(base2, rgb2, _a), 900),
             caption="Same parameters are applied to both dates; analysis arrays never change",
             width="stretch")

st.subheader("Technical graphs (for the teacher)")
import plotly.graph_objects as go
tabs = st.tabs(["R", "G", "B"])
for ch, tab in enumerate(tabs):
    with tab:
        fig = go.Figure()
        for label, rgb in (("T1 after", rgb1), ("T2 after", rgb2)):
            fig.add_trace(go.Histogram(x=rgb[..., ch].ravel()[::max(1, rgb[..., ch].size//20000)],
                                       name=label, opacity=0.6, nbinsx=64))
        for label, bands in (("T1 before", b1), ("T2 before", b2)):
            try:
                base = core.composite(bands, composite_kind, p_low, p_high)
                fig.add_trace(go.Histogram(
                    x=base[..., ch].ravel()[::max(1, base[..., ch].size//20000)],
                    name=label, opacity=0.3, nbinsx=64))
            except Exception:
                pass
        fig.update_layout(barmode="overlay", height=260,
                          paper_bgcolor=ui.PALETTE["surface"],
                          plot_bgcolor=ui.PALETTE["surface"], font_color=ui.PALETTE["text"])
        st.plotly_chart(fig, width="stretch", key=f"enh_hist_{ch}")

def png_bytes(rgb):
    buf = io.BytesIO(); Image.fromarray(rgb).save(buf, format="PNG"); return buf.getvalue()

bcol1, bcol2, bcol3, bcol4 = st.columns(4)
if bcol1.button("Apply to both dates", type="primary"):
    st.session_state["enhance"] = {"rgb1": rgb1, "rgb2": rgb2,
                                   "params": {"composite": composite_kind, "p_low": p_low,
                                              "p_high": p_high, "gamma": gamma,
                                              "brightness": brightness, "contrast": contrast,
                                              "clahe": clahe_on, "clahe_clip": clahe_clip,
                                              "clahe_tiles": clahe_tiles,
                                              "unsharp": unsharp_on, "white_balance": wb_on}}
    params.update({"percentile_low": p_low, "percentile_high": p_high, "gamma": gamma,
                   "brightness": brightness, "contrast": contrast,
                   "clahe_clip": clahe_clip, "clahe_tiles": clahe_tiles})
    ui.mark_done("Enhance")
    st.success("Enhanced display copies saved (analysis arrays unchanged).")
if bcol2.button("Reset enhancement"):
    st.session_state.pop("enhance", None)
    st.session_state.get("done", {}).pop("Enhance", None)
    st.rerun()
bcol3.download_button("Save enhanced T1 (PNG)", png_bytes(rgb1), "enhanced_t1.png", "image/png")
bcol4.download_button("Save enhanced T2 (PNG)", png_bytes(rgb2), "enhanced_t2.png", "image/png")

ui.next_step_button("Enhance")
