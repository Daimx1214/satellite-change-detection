"""Page 8 - Interactive Viewer (Feature 11, Ch.5.11 / 8.10)."""
import io

import numpy as np
import streamlit as st
from PIL import Image

import core
import ui_common as ui

ui.page_setup("8 · Interactive Viewer", "Layers, swipe comparison, overlay and pixel inspector.",
              step="Viewer")
aligned = ui.aligned_data()
if not aligned or not st.session_state.get("inputs"):
    ui.empty_state("No aligned data yet",
                   "The viewer explores aligned layers and results. Run Upload → "
                   "Preprocess → Register first, or load a sample area below.",
                   next_step="Register")
    st.stop()
b1, b2, valid, names = aligned
det = st.session_state.get("detection") or {}
enh = st.session_state.get("enhance") or {}
inputs = st.session_state["inputs"]
profile = inputs["t1"]["profile"]

def layer_rgb(name):
    if name == "T1":
        return ui.display_rgb(b1)
    if name == "T2":
        return ui.display_rgb(b2)
    if name == "Preprocessed T1":
        pre = st.session_state.get("preprocess") or {}
        return ui.display_rgb(pre.get("bands1") or b1)
    if name == "Registered T2":
        return ui.display_rgb(b2)
    if name == "Enhanced T1":
        return enh.get("rgb1", ui.display_rgb(b1))
    if name == "Enhanced T2":
        return enh.get("rgb2", ui.display_rgb(b2))
    if name == "Magnitude" and "mag" in det:
        g = core.to_uint8(np.where(det["valid"], det["mag"], np.nan), 2, 98)
        return np.dstack([g, g, g])
    if name == "Binary mask" and "binary" in det:
        g = (det["binary"] * 255).astype("uint8"); return np.dstack([g, g, g])
    if name == "Class map" and "class_map" in det:
        return core.overlay_classes(ui.display_rgb(b2), det["class_map"], 0.7)
    if name in ("NDVI", "MNDWI", "NDBI"):
        fn = {"NDVI": lambda b: core.ndvi(b["nir"], b["red"]),
              "MNDWI": lambda b: core.mndwi(b["green"], b["swir1"]),
              "NDBI": lambda b: core.ndbi(b["swir1"], b["nir"])}[name]
        try:
            g = core.to_uint8(fn(b2), 2, 98); return np.dstack([g, g, g])
        except KeyError:
            st.warning(f"{name} needs bands that are not available for this input.")
            return ui.display_rgb(b2)
    return ui.display_rgb(b2)

LAYERS = ["T1", "T2", "Preprocessed T1", "Registered T2", "Enhanced T1", "Enhanced T2",
          "Magnitude", "Binary mask", "Class map", "NDVI", "MNDWI", "NDBI"]
c1, c2 = st.columns(2)
left_name = c1.selectbox("Left image", LAYERS, index=0, format_func=lambda x: {"T1":"Earlier image (T1)","T2":"Later image (T2)","Class map":"Colour-coded change map","Binary mask":"Changed areas only","Magnitude":"Change magnitude"}.get(x,x))
right_name = c2.selectbox("Right image", LAYERS, index=1, format_func=lambda x: {"T1":"Earlier image (T1)","T2":"Later image (T2)","Class map":"Colour-coded change map","Binary mask":"Changed areas only","Magnitude":"Change magnitude"}.get(x,x))
left = core.downsample_display(layer_rgb(left_name), 1600)
right = core.downsample_display(layer_rgb(right_name), 1600)
# match shapes for comparison widgets
h = min(left.shape[0], right.shape[0]); w = min(left.shape[1], right.shape[1])
left, right = left[:h, :w], right[:h, :w]

tabs = st.tabs(["Side by side", "Swipe comparison", "Change map overlay", "Zoom and inspect"])
with tabs[0]:
    c1, c2 = st.columns(2)
    c1.image(left, caption=left_name, width="stretch")
    c2.image(right, caption=right_name, width="stretch")
with tabs[1]:
    try:
        from streamlit_image_comparison import image_comparison
        image_comparison(img1=Image.fromarray(left), img2=Image.fromarray(right),
                         label1=left_name, label2=right_name, width=900)
    except Exception:
        st.caption("Swipe component unavailable; using blend slider fallback.")
        alpha = st.slider("Blend left -> right", 0.0, 1.0, 0.5, 0.05)
        st.image(ui.blend(left, right, alpha), width="stretch")
with tabs[2]:
    opacity = st.slider("Change map opacity (%)", 0, 100, 70) / 100.0
    outline = st.toggle("Outline mode (class boundaries only)", value=False)
    if "class_map" in det:
        cls = det["class_map"]
        base = ui.display_rgb(b2)
        if outline:
            out = base.copy()
            for cid, hexcol in core.CLASS_COLORS.items():
                m = core.outline_mask(cls == cid)
                out[m] = core.hex_to_rgb(hexcol)
            st.image(core.downsample_display(out, 1200), caption="Class outlines on T2",
                     width="stretch")
        else:
            st.image(core.downsample_display(core.overlay_classes(base, cls, opacity), 1200),
                     caption="Class map overlay on T2", width="stretch")
        ui.legend_markdown(cls, det["valid"])
    else:
        st.image(ui.blend(left, right, opacity), caption="Layer blend", width="stretch")
with tabs[3]:
    import plotly.express as px
    fig = px.imshow(right, title=f"{right_name} (zoom / pan / hover)")
    fig.update_layout(paper_bgcolor=ui.PALETTE["surface"], font_color=ui.PALETTE["text"],
                      height=560)
    st.plotly_chart(fig, width="stretch", key="8_Viewer_chart_1")
    st.subheader("Pixel inspector (technical)")
    full_h, full_w = valid.shape
    c1, c2 = st.columns(2)
    row = c1.number_input("Row", 0, max(0, full_h - 1), full_h // 2)
    col = c2.number_input("Column", 0, max(0, full_w - 1), full_w // 2)
    row, col = int(row), int(col)
    info = {"row": row, "col": col, "valid": bool(valid[row, col])}
    t = profile.get("transform")
    if t is not None:
        try:
            x = t.c + col * t.a + row * t.b; y = t.f + col * t.d + row * t.e
            info["geo_x"] = round(float(x), 3); info["geo_y"] = round(float(y), 3)
            info["crs"] = str(profile.get("crs"))
        except Exception:
            pass
    for n in names:
        info[f"T1 {n}"] = None if not np.isfinite(b1[n][row, col]) else round(float(b1[n][row, col]), 4)
        info[f"T2 {n}"] = None if not np.isfinite(b2[n][row, col]) else round(float(b2[n][row, col]), 4)
    if "nir" in b1:
        info["NDVI T1"] = round(float(core.ndvi(b1["nir"], b1["red"])[row, col]), 4)
        info["NDVI T2"] = round(float(core.ndvi(b2["nir"], b2["red"])[row, col]), 4)
    if "swir1" in b1:
        info["MNDWI T2"] = round(float(core.mndwi(b2["green"], b2["swir1"])[row, col]), 4)
        info["NDBI T2"] = round(float(core.ndbi(b2["swir1"], b2["nir"])[row, col]), 4)
    if "mag" in det:
        info["magnitude"] = round(float(det["mag"][row, col]), 4)
        info["changed"] = bool(det["binary"][row, col])
        cid = int(det["class_map"][row, col])
        info["class"] = f"{cid} - {core.CLASS_NAMES.get(cid, cid)}"
    st.table([{"Field": k, "Value": str(v)} for k, v in info.items()])

pix_area, _ = ui.pixel_area_or_default(profile)
st.caption(f"Coordinates/scale: image {valid.shape[1]} x {valid.shape[0]} px · "
           f"CRS {profile.get('crs')} · pixel area {pix_area:g} m² · "
           "display copies downsampled to max ~1600 px; analysis uses full resolution.")
buf = io.BytesIO(); Image.fromarray(right).save(buf, format="PNG")
st.download_button("📥 Download this image (PNG)", buf.getvalue(),
                   f"viewer_{right_name.replace(' ', '_')}.png", "image/png")
ui.mark_done("Viewer")

ui.next_step_button("Viewer")
