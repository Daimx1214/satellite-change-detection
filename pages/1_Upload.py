"""Page 1 - Upload (Feature 1, Ch.5.1 / 8.3)."""
import datetime

import numpy as np
import streamlit as st

import core
import ui_common as ui

ui.page_setup("1 · Upload", "Supply the earlier (T1) and later (T2) image of the same place — "
                            "or load a bundled real sample area in one click.", step="Upload")
params = st.session_state["params"]

# Sync widgets from session inputs after a sample load (before instantiation).
if st.session_state.pop("_pending_widget_sync", False):
    _inp = st.session_state.get("inputs") or {}
    if st.session_state.get("sensor") in ui.SENSORS:
        st.session_state["sensor_select"] = st.session_state["sensor"]
    if _inp.get("boa_offset") in (0, -1000):
        st.session_state["boa_select"] = _inp["boa_offset"]
    for _n, _idx in (_inp.get("mapping") or {}).items():
        st.session_state[f"map_{st.session_state.get('sensor')}_{_n}"] = int(_idx)
    for _k in ("t1", "t2"):
        if (_inp.get(_k) or {}).get("date"):
            st.session_state[f"date_{_k}"] = _inp[_k]["date"]
st.session_state.setdefault("sensor_select",
                            st.session_state.get("sensor") if st.session_state.get("sensor") in ui.SENSORS
                            else ui.SENSORS[0])

ui.render_sample_cards(key_prefix="upload")
_loaded = st.session_state.get("inputs") or {}
if _loaded.get("sample"):
    _s = _loaded["sample"]
    st.success(f"Sample loaded: **{_s['title']}** — {_loaded['t1']['date']} → "
               f"{_loaded['t2']['date']}, {_loaded['t1']['meta']['width']}×"
               f"{_loaded['t1']['meta']['height']} px, CRS {_loaded['t1']['meta']['crs']}, "
               f"SCL masks {'included' if _loaded['t1'].get('mask_path') else 'not included'}. "
               f"{_s.get('attribution','')}")
    for _w in _loaded.get("warnings") or []:
        st.warning(_w)
    try:
        st.page_link(ui.STEP_PAGES["Preprocess"], label="Next step → 2 · Clean Images")
    except Exception:
        pass
    st.divider()
    st.markdown("#### …or upload your own pair instead")

sensor = st.selectbox("Which satellite? (both images must be from the same satellite)", ui.SENSORS,
                      key="sensor_select",
                      help="Both dates should use the same sensor: band widths differ "
                           "between Sentinel-2 and Landsat.")
names = ui.band_names_for(sensor)
labels = ui.SENSOR_BAND_LABELS[sensor]
boa_offset = 0
if sensor == "Sentinel-2 L2A":
    st.session_state.setdefault("boa_select", 0)
    boa_offset = st.selectbox("Advanced: BOA offset (-1000 for the sample)",
                              [0, -1000], key="boa_select",
                              help="Read BOA_ADD_OFFSET from the product metadata; "
                                   "reflectance = (DN + offset) / 10000.")
overlap_req = st.slider("Minimum overlap between the two images (%)", 30, 100,
                        int(params.get("overlap_requirement", 60)))
params["overlap_requirement"] = overlap_req

with st.expander("⚙️ Advanced settings — Band mapping (leave unchanged unless needed)"):
    st.caption("Pre-filled from the sensor choice: " +
               ", ".join(f"{n} = {labels.get(n, n)}" for n in names) +
               ". Change the indices if your stack is ordered differently.")
    mapping = {}
    cols = st.columns(len(names))
    for i, n in enumerate(names):
        default = (["red", "green", "blue"].index(n) + 1) if sensor == "Generic RGB" else i + 1
        _k = f"map_{sensor}_{n}"
        st.session_state.setdefault(_k, default)
        mapping[n] = cols[i].number_input(f"{n} ({labels.get(n, n)})", 1, 20, key=_k)

inputs, errors, warnings = {}, [], []
cols = st.columns(2)
for col, key, label in ((cols[0], "t1", "Image T1 - earlier"), (cols[1], "t2", "Image T2 - later")):
    with col:
        st.markdown(f'<div class="scd-card"><b>{label}</b></div>', unsafe_allow_html=True)
        up = st.file_uploader(label, type=["tif", "tiff", "png", "jpg", "jpeg"], key=f"up_{key}")
        st.session_state.setdefault(
            f"date_{key}",
            datetime.date(2021, 9, 1) if key == "t1" else datetime.date(2023, 9, 1))
        date = st.date_input(f"Image date ({key.upper()})", key=f"date_{key}")
        with st.expander(f"Optional mask / ground truth ({key.upper()})"):
            mask_label = ("SCL mask raster" if sensor == "Sentinel-2 L2A"
                          else "QA_PIXEL mask raster" if "Landsat" in sensor else "Mask raster")
            mask_up = st.file_uploader(mask_label, type=["tif", "tiff", "png"], key=f"mask_{key}")
            gt_up = st.file_uploader("Ground-truth change mask (evaluation mode)",
                                     type=["tif", "tiff", "png"], key=f"gt_{key}") if key == "t2" else None
        if up is not None:
            try:
                path, sha = ui.save_upload(up, key)
                meta, profile = core.open_metadata(path)   # validate by opening, not extension
                entry = {"path": path, "name": up.name, "sha256": sha, "date": date,
                         "sensor": sensor, "meta": meta, "profile": profile,
                         "boa_offset": boa_offset, "product_id": "", "tile": "",
                         "cloud_percent": None}
                if mask_up is not None:
                    mpath, _ = ui.save_upload(mask_up, key + "_mask")
                    core.open_metadata(mpath)
                    entry["mask_path"] = mpath
                if gt_up is not None:
                    gpath, _ = ui.save_upload(gt_up, "ground_truth")
                    core.open_metadata(gpath)
                    entry["gt_path"] = gpath
                inputs[key] = entry
                st.success(f"Opened OK: {meta['width']} x {meta['height']} px, "
                           f"{meta['count']} band(s), {meta['dtype']}, "
                           f"{len(up.getvalue())/1e6:.1f} MB")
                st.caption(f"SHA-256: {sha[:12]}…")
                # percentile true-colour thumbnail
                try:
                    bands, _ = core.read_bands(path, {n: mapping[n] for n in names
                                                      if mapping[n] <= meta["count"]},
                                               scale=1.0)
                    if all(n in bands for n in ("red", "green", "blue")):
                        thumb = core.downsample_display(ui.display_rgb(bands), 480)
                        st.image(thumb, caption=f"{label} true-colour thumbnail (2-98% stretch)",
                                 width="stretch")
                except Exception:
                    st.caption("Thumbnail unavailable for this band mapping.")
            except Exception as e:
                errors.append(f"{label}: file cannot be opened as raster ({e})")
                ui.friendly_error(f"Opening {label}", e)

if len(inputs) == 2:
    t1, t2 = inputs["t1"], inputs["t2"]
    m1, m2 = t1["meta"], t2["meta"]
    if not t1["date"] < t2["date"]:
        errors.append("T1 date must be earlier than T2 date (change direction: gain vs loss).")
    if t1["sensor"] != t2["sensor"]:
        warnings.append("Sensors differ between dates: band widths differ.")
    if m1["count"] != m2["count"]:
        errors.append(f"Band counts differ (T1 {m1['count']} vs T2 {m2['count']}).")
    for n in names:
        if mapping[n] > m1["count"] or mapping[n] > m2["count"]:
            errors.append(f"Band mapping for '{n}' (index {mapping[n]}) exceeds the file band count.")
    overlap = core.geographic_overlap(m1, m2)
    if overlap is not None and overlap * 100 < overlap_req:
        errors.append(f"Geographic overlap {overlap*100:.1f}% is below {overlap_req}%: "
                      "images do not cover the same area.")
    if m1["crs"] and m2["crs"] and m1["crs"] != m2["crs"]:
        warnings.append("CRS differs between dates; T2 will be reprojected onto the T1 grid.")
    if m1["pixel_size_x"] and m2["pixel_size_x"]:
        ratio = abs(m1["pixel_size_x"] - m2["pixel_size_x"]) / m1["pixel_size_x"]
        if ratio > 0.10:
            warnings.append("Pixel size differs by more than 10%; T2 will be resampled.")
    if m1["crs_is_geographic"] or m2["crs_is_geographic"]:
        warnings.append("Geographic CRS (degrees): area statistics need a projected CRS. "
                        "Reproject to the UTM zone of the image centre before measuring hectares.")
    if not m1["crs"] and not m2["crs"]:
        warnings.append("No CRS found (non-georeferenced images): registration will use "
                        "feature matching, and areas assume a nominal pixel size.")
    if sensor == "Generic RGB":
        warnings.append("Generic RGB: values are divided by 255 and are not physical "
                        "reflectance; only relative comparison is meaningful. Urban and "
                        "water spectral analyses will be disabled.")

    st.subheader("Image details")
    rows = []
    for field, label in (("width", "Width (px)"), ("height", "Height (px)"),
                         ("count", "Bands"), ("dtype", "Data type"), ("crs", "CRS"),
                         ("pixel_size_x", "Pixel size X"), ("pixel_size_y", "Pixel size Y"),
                         ("nodata", "Nodata"), ("driver", "Driver")):
        rows.append({"Field": label, "T1": str(m1.get(field)), "T2": str(m2.get(field))})
    rows.append({"Field": "Transform", "T1": str(m1.get("transform")),
                 "T2": str(m2.get("transform"))})
    rows.append({"Field": "Date", "T1": str(t1["date"]), "T2": str(t2["date"])})
    rows.append({"Field": "SHA-256 (first 12)", "T1": t1["sha256"][:12],
                 "T2": t2["sha256"][:12]})
    if overlap is not None:
        rows.append({"Field": "Geographic overlap", "T1": f"{overlap*100:.1f}%",
                     "T2": f"(requirement {overlap_req}%)"})
    st.table(rows)

    st.subheader("Check: is everything ready?")
    for e in errors:
        st.error("✗ " + e)
    for w in warnings:
        st.warning("⚠ " + w)
    if not errors:
        st.markdown('<span class="scd-badge scd-ready">✓ Ready</span>', unsafe_allow_html=True)
        for ok in ("Both files opened as rasters", "T1 earlier than T2",
                   "Same band count", "Band mapping within file band count"):
            st.success("✓ " + ok)
    else:
        st.markdown('<span class="scd-badge scd-blocked">✗ Blocked</span>', unsafe_allow_html=True)

    if st.button("Next step → Clean the images", type="primary", disabled=bool(errors)):
        previous = st.session_state.get("inputs") or {}
        changed = (previous.get("t1", {}).get("sha256") != t1["sha256"] or
                   previous.get("t2", {}).get("sha256") != t2["sha256"] or
                   st.session_state.get("sensor") != sensor)
        st.session_state["inputs"] = {**inputs, "mapping": mapping, "boa_offset": boa_offset,
                                      "overlap": overlap, "warnings": warnings}
        st.session_state["sensor"] = sensor
        if changed:
            ui.invalidate_from("Upload")
        ui.mark_done("Upload")
        st.success("✅ Images saved. Now press the Next step button below.")
else:
    if not _loaded.get("sample"):
        st.info("👆 Easiest option: press a sample area button above and the result will be generated automatically. "
                "To use your own images, upload both the earlier (T1) and later (T2) image — "
                "GeoTIFF (.tif) is best; PNG/JPG also work, but only a vegetation estimate will be available.")

ui.next_step_button("Upload")
