"""Page 3 - Register (Feature 3, Ch.5.3 / 8.5)."""
import numpy as np
import streamlit as st

import core
import ui_common as ui

ui.page_setup("3 · Register", "Make T2 overlap T1 exactly so each pixel is the same ground location.",
              step="Register")
if not ui.require("preprocess", "preprocessing",
                  "Run preprocessing first — or load a sample area and run the full pipeline.",
                  next_step="Preprocess"):
    st.stop()
pre = st.session_state["preprocess"]
inputs = st.session_state["inputs"]
names = pre["names"]; params = st.session_state["params"]
p1, p2 = inputs["t1"]["profile"], inputs["t2"]["profile"]
georef = bool(p1.get("crs") and p2.get("crs"))

with st.expander("⚙️ Advanced settings (leave unchanged unless needed)"):
    mode = st.radio("Registration mode", ["Auto", "Georeference", "Feature-based"], horizontal=True,
                    help="Auto picks georeference when both images have a CRS, else ORB feature matching.")
    model = st.radio("Transform model (feature-based)", ["Homography", "Affine"], horizontal=True)
    c1, c2, c3 = st.columns(3)
    n_feat = c1.slider("ORB features", 1000, 20000, int(params.get("orb_features", 5000)), 500)
    ratio = c2.slider("Match ratio (Lowe)", 0.6, 0.9, float(params.get("match_ratio", 0.75)), 0.01)
    ransac = c3.slider("RANSAC reprojection threshold (px)", 1.0, 8.0,
                       float(params.get("ransac_thr", 3.0)), 0.5)
    a1, a2 = st.columns(2)
    accept_inliers = a1.number_input("Accept: minimum inliers", 1, 5000,
                                     int(params.get("accept_inliers", 30)),
                                     help="Feature-based registration is accepted automatically "
                                          "only at or above this many RANSAC inliers.")
    accept_rmse = a2.number_input("Accept: maximum RMSE (px)", 0.1, 10.0,
                                  float(params.get("accept_rmse", 1.5)), 0.1)
    params.update({"accept_inliers": int(accept_inliers), "accept_rmse": float(accept_rmse)})
    st.caption(f"Georeferenced inputs: {'yes — Auto will reproject T2 onto the T1 grid' if georef else 'no — feature matching (ORB + RANSAC) will be used'}.")
    common_crop = st.toggle("Crop to common valid rectangle after registration", value=False)
    override = st.checkbox("Override: accept registration even if metrics miss the target "
                           "(warning will be recorded)")

if core.grids_aligned(p1, p2):
    st.success("Already aligned: T1 and T2 share shape, CRS and transform (grid assertion passed).")

def finish(bands2_aligned, valid, metrics, method_label):
    bands1 = pre["bands1"]
    if common_crop:
        s1 = ui.stack_from_bands(bands1, names)
        s2 = ui.stack_from_bands(bands2_aligned, names)
        s1, s2, valid, box = core.common_crop(s1, s2, valid)
        bands1 = ui.bands_from_stack(s1, names)
        bands2_aligned = ui.bands_from_stack(s2, names)
        metrics["common_crop_box"] = str(box)
    st.session_state["aligned"] = {"bands1": bands1, "bands2": bands2_aligned,
                                   "valid": valid, "names": names}
    st.session_state["registration"] = {"metrics": metrics, "method": method_label,
                                        "override": override}
    params.update({"orb_features": n_feat, "match_ratio": ratio, "ransac_thr": ransac})
    ui.invalidate_from("Register")
    ui.mark_done("Register")

if st.button("🎯 Align the images", type="primary"):
    use_geo = mode == "Georeference" or (mode == "Auto" and georef)
    try:
        with st.spinner("Registering T2 onto the T1 grid…"):
            if use_geo:
                if not georef:
                    raise ValueError("Georeference mode needs a CRS on both images; "
                                     "use Feature-based mode instead.")
                if core.grids_aligned(p1, p2) and pre["bands1"]["red"].shape == pre["bands2"]["red"].shape:
                    valid = pre["valid"]
                    finish(pre["bands2"], valid,
                           {"method": "already aligned (same grid)", "inliers": "n/a",
                            "rmse_px": 0.0}, "Georeference (already aligned)")
                else:
                    from rasterio.warp import Resampling
                    s2 = ui.stack_from_bands(pre["bands2"], names)
                    # bands bilinear; valid mask nearest (class codes never interpolated)
                    aligned = core.reproject_array_to_reference(s2, p2, p1, Resampling.bilinear)
                    v2 = core.reproject_array_to_reference(
                        pre["valid2"].astype("float32")[None], p2, p1,
                        Resampling.nearest, dst_nodata=0.0)[0] > 0.5
                    # if shapes were cropped in preprocess, trim/pad to T1 shape
                    h, w = pre["valid"].shape
                    aligned = aligned[:, :h, :w]; v2 = v2[:h, :w]
                    valid = pre["valid1"][:h, :w] & v2 & np.all(np.isfinite(aligned), axis=0)
                    aligned = core.apply_valid_mask(aligned, valid)
                    finish(ui.bands_from_stack(aligned, names), valid,
                           {"method": "reproject to T1 grid (bilinear bands, nearest mask)",
                            "inliers": "n/a", "rmse_px": 0.0}, "Georeference")
                st.success("Registration complete (georeferenced path).")
            else:
                rgb1 = ui.display_rgb(pre["bands1"]); rgb2 = ui.display_rgb(pre["bands2"])
                import cv2
                g1 = cv2.cvtColor(rgb1, cv2.COLOR_RGB2GRAY)
                g2 = cv2.cvtColor(rgb2, cv2.COLOR_RGB2GRAY)
                res = core.register_with_stats(
                    g1, g2, n_feat, ratio, ransac,
                    model="homography" if model == "Homography" else "affine")
                H, inliers, rmse, size = res["H"], res["inliers"], res["rmse_px"], res["size"]
                s2 = ui.stack_from_bands(pre["bands2"], names)
                warped, footprint = core.warp_stack(s2, H, size)
                valid = pre["valid"] & footprint & np.all(np.isfinite(warped), axis=0)
                warped = core.apply_valid_mask(warped, valid)
                ref_pts, mov_pts = res["ref_pts"], res["mov_pts"]
                metrics = {"method": f"ORB + RANSAC ({model.lower()})",
                           "matches": res["matches"],
                           "inliers": inliers, "rmse_px": round(rmse, 3),
                           "H": np.round(H, 6).tolist()}
                ok = inliers >= params.get("accept_inliers", 30) and rmse <= params.get("accept_rmse", 1.5)
                st.session_state["_reg_candidate"] = {
                    "bands2": ui.bands_from_stack(warped, names), "valid": valid,
                    "metrics": metrics, "ok": ok,
                    "ref_pts": ref_pts, "mov_pts": mov_pts, "H": H}
                if ok or override:
                    finish(ui.bands_from_stack(warped, names), valid, metrics,
                           metrics["method"] + (" (override)" if override and not ok else ""))
                    st.success("Registration accepted.")
                else:
                    st.warning(f"Metrics miss the target (inliers {inliers}, RMSE {rmse:.2f} px). "
                               "Review below, then Accept anyway with Override, or adjust "
                               "parameters / use the georeferenced path.")
    except Exception as e:
        ui.friendly_error("Registration", e)
        st.info("Suggestions: increase ORB features, relax the match ratio, check both "
                "images show the same area, or use georeferenced scenes.")

cand = st.session_state.get("_reg_candidate")
reg = st.session_state.get("registration")
metrics = (cand or {}).get("metrics") or (reg or {}).get("metrics")
if metrics:
    inliers = metrics.get("inliers"); rmse = metrics.get("rmse_px")
    c1, c2, c3, c4 = st.columns(4)
    def colour(ok):
        return "🟢" if ok else "🔴"
    tgt_i = int(params.get("accept_inliers", 30)); tgt_r = float(params.get("accept_rmse", 1.5))
    c1.metric("Good matches", metrics.get("matches", "n/a"))
    c2.metric("Inliers", inliers,
              delta=f"{colour(isinstance(inliers,int) and inliers>=tgt_i)} target ≥ {tgt_i}"
              if isinstance(inliers, int) else "georeferenced")
    c3.metric("RMSE (px)", rmse,
              delta=f"{colour(isinstance(rmse,(int,float)) and rmse<=tgt_r)} target ≤ {tgt_r}")
    c4.metric("Method", metrics.get("method", ""))
    if cand and not reg:
        if st.button("Accept registration"):
            if cand["ok"] or override:
                finish(cand["bands2"], cand["valid"], cand["metrics"], cand["metrics"]["method"])
                st.success("Registration accepted. Go to **4 Enhance** or **5 Detect Change**.")
            else:
                st.error("Tick Override first to accept below-target metrics.")

aligned = ui.aligned_data()
if aligned:
    b1, b2, valid, _ = aligned
    rgb1, rgb2 = ui.display_rgb(b1), ui.display_rgb(b2)
    tabs = st.tabs(["Checkerboard check", "Slider compare", "Blink check", "Matched points"])
    with tabs[0]:
        st.image(core.downsample_display(ui.checkerboard(rgb1, rgb2), 900),
                 caption="Checkerboard: alternating T1/T2 tiles - edges should line up",
                 width="stretch")
    with tabs[1]:
        alpha = st.slider("Blend T1 -> T2", 0.0, 1.0, 0.5, 0.05)
        st.image(core.downsample_display(ui.blend(rgb1, rgb2, alpha), 900),
                 width="stretch")
    with tabs[2]:
        show_t2 = st.toggle("Blink: show T2 (off = T1)", value=False)
        st.image(core.downsample_display(rgb2 if show_t2 else rgb1, 900),
                 caption="Toggle rapidly to blink-compare alignment", width="stretch")
    with tabs[3]:
        pts = (cand or {}).get("ref_pts")
        if pts is not None and len(pts):
            import plotly.graph_objects as go
            fig = go.Figure()
            fig.add_trace(go.Image(z=core.downsample_display(rgb1, 900)))
            _sx = min(1.0, 900 / max(rgb1.shape[1], rgb1.shape[0]))
            fig.add_trace(go.Scatter(x=pts[:, 0] * _sx, y=pts[:, 1] * _sx, mode="markers",
                                     marker=dict(color=ui.PALETTE["primary"], size=5),
                                     name="Matched points (T1 coords)"))
            fig.update_layout(yaxis=dict(autorange="reversed"), height=420,
                              paper_bgcolor=ui.PALETTE["surface"],
                              plot_bgcolor=ui.PALETTE["surface"],
                              font_color=ui.PALETTE["text"],
                              xaxis_title="column (px)", yaxis_title="row (px)")
            st.plotly_chart(fig, width="stretch", key="3_Register_chart_1")
        else:
            st.info("Matched points are shown for feature-based registration.")
    st.caption(f"Valid pixels after registration: {int(valid.sum()):,} "
               f"({100.0*float(valid.mean()):.2f}%). Warped footprint outside T1 is invalid.")

ui.next_step_button("Register")
