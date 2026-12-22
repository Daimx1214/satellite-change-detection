#!/usr/bin/env python3
"""End-to-end SYNTHETIC QA smoke test. All data here is synthetic and labelled
as such; it verifies the pipeline mechanics only - it is NOT a real result and
must never be reported as one. Builds a small 5-band GeoTIFF pair
(EPSG:32642, 10 m) with known vegetation->water / vegetation->urban changes,
then runs preprocess -> register (georef) -> detect -> classify -> stats ->
evaluate -> exports (PNG/GeoTIFF/GeoJSON/CSV) -> PDF report, asserting numbers."""
import io
import os
import sys
import tempfile

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import core  # noqa: E402
from core.report import build_report, figure_class_map, figure_histogram, figure_image  # noqa: E402

H = W = 120
# reflectance spectra: blue, green, red, nir, swir1
VEG = [0.04, 0.08, 0.05, 0.40, 0.15]
WATER = [0.06, 0.08, 0.05, 0.02, 0.01]
URBAN = [0.10, 0.10, 0.15, 0.20, 0.30]
SOIL = [0.08, 0.10, 0.15, 0.20, 0.12]


def make_scene(changes):
    """changes: list of (r0,r1,c0,c1,spectrum). Base = vegetation + soil strip."""
    stack = np.zeros((5, H, W), "float32")
    for i, v in enumerate(VEG):
        stack[i] = v
    for i, v in enumerate(SOIL):
        stack[i, 90:, :] = v
    rng = np.random.default_rng(7)
    stack += rng.normal(0, 0.002, stack.shape).astype("float32")
    for r0, r1, c0, c1, spec in changes:
        for i, v in enumerate(spec):
            stack[i, r0:r1, c0:c1] = v + rng.normal(0, 0.002, (r1-r0, c1-c0))
    return stack


def write_tif(path, stack_dn):
    import rasterio
    from rasterio.transform import Affine
    from rasterio.crs import CRS
    prof = {"driver": "GTiff", "height": H, "width": W, "count": 5, "dtype": "uint16",
            "crs": CRS.from_epsg(32642), "transform": Affine(10, 0, 500000, 0, -10, 4000000)}
    with rasterio.open(path, "w", **prof) as dst:
        dst.write(np.clip(stack_dn, 0, 10000).astype("uint16"))


def main():
    tmp = tempfile.mkdtemp(prefix="scd_qa_synthetic_")
    print(f"SYNTHETIC QA (not real data) in {tmp}")
    # T1 all vegetation; T2: veg->water block 20x20, veg->urban block 20x20
    t1 = make_scene([])
    t2 = make_scene([(10, 30, 10, 30, WATER), (50, 70, 50, 70, URBAN)])
    write_tif(os.path.join(tmp, "t1.tif"), t1 * 10000)
    write_tif(os.path.join(tmp, "t2.tif"), t2 * 10000)
    # SCL mask: all vegetation (4) except a cloud patch (9) on T2
    import rasterio
    from rasterio.transform import Affine
    from rasterio.crs import CRS
    scl = np.full((H, W), 4, "uint8"); scl[0:5, 0:5] = 9
    with rasterio.open(os.path.join(tmp, "scl_t2.tif"), "w", driver="GTiff", height=H,
                       width=W, count=1, dtype="uint8", crs=CRS.from_epsg(32642),
                       transform=Affine(10, 0, 500000, 0, -10, 4000000)) as dst:
        dst.write(scl, 1)

    mapping = {"blue": 1, "green": 2, "red": 3, "nir": 4, "swir1": 5}
    b1, prof1 = core.read_bands(os.path.join(tmp, "t1.tif"), mapping)
    b2, prof2 = core.read_bands(os.path.join(tmp, "t2.tif"), mapping)
    names = list(mapping)
    scl_raw, _, _ = core.read_raw(os.path.join(tmp, "scl_t2.tif"))
    valid = core.sentinel2_valid_mask(scl_raw[0].astype(int))
    assert int((~valid).sum()) == 25, "cloud patch must mask 25 px"
    print(f"masked cloud pixels: {int((~valid).sum())} (expected 25)")

    # preprocess: denoise + apply mask
    s1 = core.apply_valid_mask(core.denoise_stack(
        np.stack([b1[n] for n in names]), "median", 3), valid)
    s2 = core.apply_valid_mask(core.denoise_stack(
        np.stack([b2[n] for n in names]), "median", 3), valid)
    b1 = {n: s1[i] for i, n in enumerate(names)}
    b2 = {n: s2[i] for i, n in enumerate(names)}

    # register: georeference path - grids already aligned
    assert core.grids_aligned(prof1, prof2), "synthetic grids must be aligned"
    print("registration: already-aligned grid assertion passed (georef path)")

    # detect
    mag, mvalid = core.change_magnitude(s1, s2)
    raw, t = core.threshold_change(mag, mvalid, method="otsu")
    binary = core.clean_mask(raw, min_pixels=5, ksize=3) & mvalid
    cls = core.add_other_change(core.classify_changes(b1, b2, mvalid), binary, mvalid)
    pix_area = core.pixel_area_m2(prof1)
    assert pix_area == 100.0
    stats = core.change_stats(binary, mvalid, pix_area)
    rows = core.class_area_table(cls, mvalid, pix_area)
    print(f"threshold t={t:.4f} changed={stats['changed_pixels']} px "
          f"({stats['percent_change']:.2f}%, {stats['changed_area_ha']:.2f} ha) "
          f"valid={stats['valid_pixels']}")
    for r in rows:
        print(f"  class {r[0]}: {r[1]} px, {r[2]:.2f} ha, {r[3]:.2f}%")
    water_px = int((cls == 4).sum()); urban_px = int((cls == 3).sum())
    assert water_px > 300, f"water gain block (400 px) not found: {water_px}"
    assert urban_px > 300, f"urban block (400 px) not found: {urban_px}"

    # evaluate vs known synthetic truth
    truth = np.zeros((H, W), bool); truth[10:30, 10:30] = True; truth[50:70, 50:70] = True
    ev = core.evaluate(binary, truth, mvalid)
    print(f"evaluation vs synthetic truth: P={ev['precision']:.3f} R={ev['recall']:.3f} "
          f"F1={ev['f1']:.3f} IoU={ev['iou']:.3f} OA={ev['oa']:.3f} K={ev['kappa']:.3f} "
          f"TP={ev['tp']} FP={ev['fp']} FN={ev['fn']} TN={ev['tn']}")
    assert ev["f1"] > 0.9, "synthetic detection F1 too low"

    # exports
    rgb2 = core.composite(b2, "true-colour")
    png = figure_class_map(cls, rgb2, 0.7, "Synthetic QA change map (not real data)")
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    tif = core.geotiff_bytes(cls, prof1)
    assert len(tif) > 100
    gj = core.mask_to_geojson(binary, prof1, cls)
    assert gj["features"], "GeoJSON must contain change polygons"
    print(f"exports: PNG {len(png)} B, GeoTIFF {len(tif)} B, "
          f"GeoJSON {len(gj['features'])} feature(s)")

    # PDF report
    pdf_path = os.path.join(tmp, "qa_report.pdf")
    figs = {"t1": figure_image(core.composite(b1, "true-colour"), "T1 synthetic"),
            "t2": figure_image(rgb2, "T2 synthetic"),
            "change_map": png,
            "magnitude_histogram": figure_histogram(mag[mvalid], t)}
    build_report(pdf_path,
                 {"title": "SYNTHETIC QA - not a real result", "author": "QA",
                  "date_t1": "2021-09-01", "date_t2": "2023-09-01",
                  "sensor_t1": "Sentinel-2 L2A", "sensor_t2": "Sentinel-2 L2A"},
                 stats=stats, class_rows=rows, figures=figs,
                 parameters={"threshold_method": "otsu", "threshold": f"{t:.4f}"},
                 warnings=[], evaluation=ev)
    size = os.path.getsize(pdf_path)
    with open(pdf_path, "rb") as f:
        assert f.read(4) == b"%PDF"
    print(f"PDF report: {size} bytes at {pdf_path}")

    # RGB ORB shift test
    import cv2
    rng = np.random.default_rng(3)
    img = cv2.GaussianBlur((rng.random((500, 500)) * 255).astype("uint8"), (0, 0), 2)
    img = cv2.convertScaleAbs(img, alpha=2.0, beta=-100)
    M = np.array([[1, 0, 15], [0, 1, -9], [0, 0, 1]], "float64")
    mov = cv2.warpPerspective(img, M, (500, 500))
    Hm, inliers, rmse, size_wh = core.register_orb(img, mov)
    print(f"ORB shift test: inliers={inliers} RMSE={rmse:.3f} px")
    assert inliers >= 30 and rmse < 1.5
    print("SYNTHETIC QA SMOKE: ALL ASSERTIONS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
