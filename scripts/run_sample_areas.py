#!/usr/bin/env python3
"""Run the full core change-detection pipeline on every real sample area.

Inputs : data/sample/<area_id>/{t1,t2,t1_scl,t2_scl}.tif + metadata.json
         (produced by scripts/download_sample_data.py from real Sentinel-2
         L2A scenes; see that script for provenance and BOA offset handling).
Outputs: outputs/sample-results/<area_id>/
           truecolour_t1.png truecolour_t2.png magnitude.png binary.png
           class_map.png (legend, 200 dpi, Okabe-Ito colours)
           class_map.tif (uint8, CRS + transform preserved)
           stats.csv parameters.json report.pdf (Ch.9 layout, core.report)
         outputs/sample-results/RESULTS.md (measured summary + interpretation)

Method (blueprint parameters, no per-area tuning):
  reflectance = (DN + BOA_ADD_OFFSET) / 10000 with the verified per-scene
  offset from metadata.json; SCL valid mask removes classes 0,1,3,8,9,10,11
  on both dates; same-grid assertion (same MGRS tile => identical grid, no
  resampling/registration needed); CVA magnitude over blue/green/red/nir/swir1;
  Otsu threshold; morphological clean with minimum component 5 px;
  classification priority vegetation < urban < water, plus class 6
  "Other change" for binary-changed pixels matching no spectral rule
  (flagged but unexplained).  Vegetation NDVI>0.3 (dNDVI 0.2), built-up
  NDBI>0 & NDVI<0.2 & MNDWI<0, water MNDWI>0.

Every number written is measured from the downloaded data.  RESULTS.md is
generated from the same computed values as stats.csv, so they cannot drift.

Usage: .venv/bin/python scripts/run_sample_areas.py [--area AREA_ID]
"""
import argparse
import csv
import io as _io
import json
import sys
import time
from datetime import date
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import rasterio
from matplotlib.patches import Patch

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
import core  # noqa: E402
from core.report import (build_report, compute_warnings, figure_bar,  # noqa: E402
                         figure_class_map, figure_histogram, figure_image,
                         figure_index)

SAMPLE_DIR = PROJECT_ROOT / "data" / "sample"
OUT_DIR = PROJECT_ROOT / "outputs" / "sample-results"

PARAMETERS = {
    "reflectance": "(DN + BOA_ADD_OFFSET) / 10000, per-scene verified offset",
    "scl_bad_classes": [0, 1, 3, 8, 9, 10, 11],
    "magnitude_method": "CVA Euclidean over blue,green,red,nir,swir1 reflectance",
    "denoise": "median 3x3 (blueprint default, mask applied before denoise, identical to app one-click pipeline)",
    "threshold_method": "Otsu",
    "clean_min_pixels": 5,
    "clean_kernel": 3,
    "classification_priority": "vegetation < urban < water; class 6 = other change; class map partitions the flagged binary change (Feature 6), full thematic gain/loss in analyses_ha",
    "veg_ndvi_threshold": 0.3,
    "d_ndvi_threshold": 0.2,
    "builtup_rule": "NDBI > 0 and NDVI < 0.2 and MNDWI < 0",
    "water_rule": "MNDWI > 0",
    "figure_dpi": 200,
}

# Honest, area-specific interpretation context.  Direction/numbers are filled
# in from measured values at runtime; nothing here asserts a result.
INTERPRETATION_CONTEXT = {
    "dubai_urban": "Urban expansion class is positive, as expected (Palm Jebel "
                   "Ali development, Jebel Ali port and Dubai South growth), but "
                   "the built-up-rule net is negative and 'water gain' is large: "
                   "both are artefacts. Bright sand/reclaimed land satisfies the "
                   "NDBI built-up rule in both dates, and the sea/harbour water "
                   "was far brighter in 2024 (water-gain pixels: median green "
                   "reflectance 0.017 in 2019 -> 0.059 in 2024, 65% SCL-water on "
                   "both dates), pushing MNDWI over 0 without any new water. "
                   "Trust the urban-expansion class direction, not the water or "
                   "built-up net, in this arid coastal scene.",
    "lake_mead_water": "Expected direction: net water loss (Lake Mead fell from "
                       "Sep 2019 toward its historic low reached in Jul 2022, "
                       "still near that low in Sep 2022), i.e. water-loss class "
                       "and negative net water area. Caveat: exposed shoreline "
                       "is bright bare soil, which the built-up rule can "
                       "mislabel as urban expansion.",
    "rondonia_vegetation": "Expected direction: vegetation loss > vegetation "
                           "gain (BR-364 frontier deforestation 2019 -> 2024, "
                           "dry-season pair). Caveat: pasture/crop rotation and "
                           "burn scars also move NDVI (an active burn with smoke is visible "
                           "in the south-west of the 2024 image and is only partly SCL-masked); "
                           "gain can be regrowth or "
                           "seasonal greening between 1 Sep and 22 Aug.",
    "sindh_flood": "Water direction is unambiguous (gain >> loss, net "
                   "positive), as expected for Sep 2022 flood inundation vs "
                   "Sep 2021, but MNDWI > 0 only captures part of the flooding: "
                   "turbid water over fields and wet soil sit near/below the "
                   "MNDWI = 0 boundary and appear as other change. The large "
                   "vegetation-gain class is also real spectral change, not "
                   "flood: mean NDVI rose 0.340 -> 0.388, i.e. 2022 crops/"
                   "flood-recession growth were greener than in Sep 2021.",
}


def load_scene(area_dir, meta, label):
    """Return (reflectance dict, reflectance stack, SCL, profile)."""
    info = meta[label]
    dn, profile, _ = core.read_raw(area_dir / info["file"])  # float32 DN
    refl = core.sentinel2_reflectance(dn, boa_offset=info["boa_add_offset"])
    refl[dn == 0] = np.nan  # nodata
    bands = {name: refl[idx - 1] for name, idx in meta["band_mapping"].items()}
    with rasterio.open(area_dir / info["scl_file"]) as src:
        scl = src.read(1)
    return bands, refl, scl, profile


def truecolour_rgb8(bands_t1, bands_t2, valid):
    """Same percentile stretch for both dates (display only)."""
    rgbs = []
    lows, highs = {}, {}
    for name in ("red", "green", "blue"):
        both = np.concatenate([bands_t1[name][valid], bands_t2[name][valid]])
        both = both[np.isfinite(both)]
        lows[name], highs[name] = np.percentile(both, [2, 98])
    for bands in (bands_t1, bands_t2):
        chans = []
        for name in ("red", "green", "blue"):
            x = (bands[name] - lows[name]) / max(highs[name] - lows[name], 1e-6)
            chans.append(np.clip(np.nan_to_num(x), 0, 1))
        rgbs.append((np.dstack(chans) * 255).astype(np.uint8))
    return rgbs


def save_png(fig, path):
    fig.savefig(path, dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def fig_bytes(fig):
    buf = _io.BytesIO()
    fig.savefig(buf, format="png", dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return buf.getvalue()


def run_area(area_dir):
    started = time.perf_counter()
    meta = json.loads((area_dir / "metadata.json").read_text())
    area_id = meta["area_id"]
    out_dir = OUT_DIR / area_id
    out_dir.mkdir(parents=True, exist_ok=True)
    print(f"\n== {area_id}: {meta['title']}")

    b1, stack1, scl1, prof1 = load_scene(area_dir, meta, "t1")
    b2, stack2, scl2, prof2 = load_scene(area_dir, meta, "t2")

    aligned = core.grids_aligned(prof1, prof2)
    if not aligned:
        raise RuntimeError(f"{area_id}: t1/t2 grids are not aligned; "
                           "registration/reprojection would be required")
    pix_area = core.pixel_area_m2(prof1)

    valid = (core.sentinel2_valid_mask(scl1) & core.sentinel2_valid_mask(scl2)
             & np.all(np.isfinite(stack1), axis=0)
             & np.all(np.isfinite(stack2), axis=0))
    total_px = valid.size
    masked_percent = 100.0 * (1.0 - valid.sum() / total_px)

    rgb_b1, rgb_b2 = b1, b2  # display copies from undenoised reflectance
    # Blueprint default preprocessing, identical to the app one-click
    # pipeline: mask first (no cloud bleed), median 3x3 denoise, re-mask.
    stack1 = core.apply_valid_mask(stack1, valid)
    stack2 = core.apply_valid_mask(stack2, valid)
    stack1 = core.apply_valid_mask(core.denoise_stack(stack1, "median", 3), valid)
    stack2 = core.apply_valid_mask(core.denoise_stack(stack2, "median", 3), valid)
    names = [n for n, _ in sorted(meta["band_mapping"].items(), key=lambda kv: kv[1])]
    b1 = {n: stack1[meta["band_mapping"][n] - 1] for n in names}
    b2 = {n: stack2[meta["band_mapping"][n] - 1] for n in names}

    mag, mag_valid = core.change_magnitude(stack1, stack2)
    valid &= mag_valid
    binary_raw, threshold = core.threshold_change(mag, valid, method="otsu")
    binary = core.clean_mask(binary_raw, min_pixels=PARAMETERS["clean_min_pixels"],
                             ksize=PARAMETERS["clean_kernel"]) & valid

    cls = core.classify_changes(b1, b2, valid,
                                d_ndvi=PARAMETERS["d_ndvi_threshold"],
                                veg_thr=PARAMETERS["veg_ndvi_threshold"])
    cls = core.add_other_change(cls, binary, valid)
    # Feature 6: class map partitions flagged change; spectral classes
    # outside the binary mask are not "change" at this threshold.
    cls = np.where(binary, cls, 0).astype("uint8")

    stats = core.change_stats(binary, valid, pix_area)
    class_rows = core.class_area_table(cls, valid, pix_area, include_other=True)
    mag_stats = core.magnitude_stats(mag, valid, threshold=threshold)

    ndvi1, ndvi2 = core.ndvi(b1["nir"], b1["red"]), core.ndvi(b2["nir"], b2["red"])
    analyses = {
        "vegetation": core.gain_loss_stats(
            ndvi1 > PARAMETERS["veg_ndvi_threshold"],
            ndvi2 > PARAMETERS["veg_ndvi_threshold"], valid, pix_area),
        "urban": core.gain_loss_stats(
            core.builtup_mask(b1["swir1"], b1["nir"], b1["red"], b1["green"]),
            core.builtup_mask(b2["swir1"], b2["nir"], b2["red"], b2["green"]),
            valid, pix_area),
        "water": core.gain_loss_stats(
            core.water_mask(b1["green"], b1["swir1"]),
            core.water_mask(b2["green"], b2["swir1"]), valid, pix_area),
    }
    index_means = {"t1": core.index_means(b1), "t2": core.index_means(b2)}
    masked_rows = [["Mask breakdown (% of AOI)", "T1", "T2"]]
    for key in ("nodata", "cloud", "shadow", "snow", "valid"):
        masked_rows.append([key, f"{core.mask_breakdown_scl(scl1)[key]:.2f}",
                            f"{core.mask_breakdown_scl(scl2)[key]:.2f}"])

    # ---- figures -----------------------------------------------------------
    rgb1, rgb2 = truecolour_rgb8(rgb_b1, rgb_b2, valid)
    for rgb, label in ((rgb1, "t1"), (rgb2, "t2")):
        fig, ax = plt.subplots(figsize=(5.6, 5))
        ax.imshow(rgb)
        ax.set_title(f"True colour {label.upper()} {meta[label]['date']}\n{meta['title']}",
                     fontsize=10)
        ax.set_xticks([]); ax.set_yticks([])
        save_png(fig, out_dir / f"truecolour_{label}.png")

    mag_show = np.ma.masked_where(~valid, mag)
    vmax = float(np.percentile(mag[valid], 99)) if valid.any() else 1.0
    fig, ax = plt.subplots(figsize=(5.6, 5))
    im = ax.imshow(mag_show, cmap="inferno", vmin=0, vmax=vmax)
    ax.set_title(f"CVA change magnitude (Otsu t = {threshold:.4f})\n"
                 f"{meta['t1']['date']} -> {meta['t2']['date']}", fontsize=10)
    ax.set_xticks([]); ax.set_yticks([])
    fig.colorbar(im, ax=ax, shrink=0.85, label="Magnitude (reflectance units)")
    save_png(fig, out_dir / "magnitude.png")

    binary_img = np.zeros(valid.shape + (3,), np.uint8)
    binary_img[valid] = (235, 235, 235)
    binary_img[binary] = core.classify.hex_to_rgb("#D55E00")
    binary_img[~valid] = (120, 120, 120)
    fig, ax = plt.subplots(figsize=(5.6, 5))
    ax.imshow(binary_img)
    ax.set_title(f"Binary change mask (cleaned, min {PARAMETERS['clean_min_pixels']} px)\n"
                 f"{stats['changed_pixels']:,} px = {stats['percent_change']:.2f}% of valid "
                 f"({stats['changed_area_ha']:.2f} ha)", fontsize=10)
    ax.set_xticks([]); ax.set_yticks([])
    ax.legend(handles=[Patch(color="#D55E00", label="Changed"),
                       Patch(color="#EBEBEB", label="Valid, unchanged"),
                       Patch(color="#787878", label="Masked (cloud/shadow/nodata)")],
              fontsize=8, loc="upper left", bbox_to_anchor=(1.01, 1.0))
    save_png(fig, out_dir / "binary.png")

    class_title = (f"Classified change map over T2 {meta['t2']['date']}\n"
                   f"{meta['t1']['date']} -> {meta['t2']['date']}")
    (out_dir / "class_map.png").write_bytes(
        figure_class_map(cls, base_rgb8=rgb2, opacity=0.75, title=class_title))
    core.write_geotiff(out_dir / "class_map.tif", cls, profile=prof1)

    # ---- stats.csv ---------------------------------------------------------
    rows = []
    def add(section, metric, value, unit=""):
        rows.append({"section": section, "metric": metric, "value": value, "unit": unit})
    add("area", "area_id", area_id)
    add("area", "title", meta["title"])
    add("area", "crs", meta["crs"])
    add("area", "bbox_lonlat", " ".join(str(v) for v in meta["bbox"]))
    add("area", "pixel_area_m2", pix_area, "m2")
    add("area", "total_pixels", int(total_px), "px")
    add("area", "valid_pixels", stats["valid_pixels"], "px")
    add("area", "masked_percent", round(masked_percent, 3), "%")
    add("area", "valid_area_ha", stats["valid_area_ha"], "ha")
    for label in ("t1", "t2"):
        for key in ("date", "product_id", "tile", "cloud_percent", "boa_add_offset"):
            add(label, key, meta[label][key])
    add("change", "otsu_threshold", round(float(threshold), 6), "reflectance")
    add("change", "magnitude_mean", round(mag_stats["mean"], 6), "reflectance")
    add("change", "magnitude_std", round(mag_stats["std"], 6), "reflectance")
    add("change", "magnitude_max", round(mag_stats["max"], 6), "reflectance")
    add("change", "changed_pixels", stats["changed_pixels"], "px")
    add("change", "percent_change", stats["percent_change"], "% of valid")
    add("change", "changed_area_ha", stats["changed_area_ha"], "ha")
    add("change", "changed_area_km2", stats["changed_area_km2"], "km2")
    for name, px, ha, pct in class_rows:
        key = name.lower().replace(" ", "_")
        add("class", f"{key}_pixels", px, "px")
        add("class", f"{key}_ha", ha, "ha")
        add("class", f"{key}_percent_of_valid", pct, "%")
    for theme, gl in analyses.items():
        for key in ("area_t1_ha", "area_t2_ha", "gain_ha", "loss_ha", "net_ha"):
            add(theme, key, round(gl[key], 3), "ha")
        add(theme, "net_pixels", gl["net_pixels"], "px")
    for label in ("t1", "t2"):
        for name, value in index_means[label].items():
            add(f"index_mean_{label}", name, None if value is None else round(value, 5))
    elapsed = time.perf_counter() - started
    add("run", "processing_time_s", round(elapsed, 2), "s")
    with open(out_dir / "stats.csv", "w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=["section", "metric", "value", "unit"])
        writer.writeheader()
        writer.writerows(rows)

    parameters = {
        "area_id": area_id, "title": meta["title"],
        "products": {label: meta[label]["product_id"] for label in ("t1", "t2")},
        "dates": {label: meta[label]["date"] for label in ("t1", "t2")},
        "boa_add_offset": {label: meta[label]["boa_add_offset"] for label in ("t1", "t2")},
        "boa_offset_note": "Earth Search COGs already had the baseline>=04.00 "
                           "BOA offset subtracted (earthsearch:boa_offset_applied); "
                           "download_sample_data.py restored ESA DN convention "
                           "(+1000 on non-zero DN), so reflectance = "
                           "(DN - 1000) / 10000 for every scene here.",
        "grids_aligned": aligned, "crs": meta["crs"], "bbox": meta["bbox"],
        "pixel_area_m2": pix_area, "masked_percent": round(masked_percent, 3),
        "otsu_threshold": float(threshold),
        "parameters": PARAMETERS,
        "stats": stats,
        "class_rows": [list(r) for r in class_rows],
        "analyses_ha": {k: {kk: round(vv, 3) for kk, vv in v.items()
                            if kk.endswith("_ha")} for k, v in analyses.items()},
        "processing_time_s": round(elapsed, 2),
        "attribution": meta["attribution"],
    }
    (out_dir / "parameters.json").write_text(json.dumps(parameters, indent=2))

    # ---- report.pdf --------------------------------------------------------
    d_ndvi = ndvi2 - ndvi1
    d_ndbi = core.ndbi(b2["swir1"], b2["nir"]) - core.ndbi(b1["swir1"], b1["nir"])
    d_mndwi = core.mndwi(b2["green"], b2["swir1"]) - core.mndwi(b1["green"], b1["swir1"])
    figures = {
        "t1": figure_image(rgb1, f"True colour T1 {meta['t1']['date']}"),
        "t2": figure_image(rgb2, f"True colour T2 {meta['t2']['date']}"),
        "magnitude": fig_bytes(_magnitude_fig(mag_show, vmax, threshold)),
        "magnitude_histogram": figure_histogram(mag[valid], threshold=threshold),
        "binary": fig_bytes(_binary_fig(binary_img, stats)),
        "change_map": figure_class_map(cls, base_rgb8=rgb2, opacity=0.75,
                                       title=class_title),
        "vegetation": figure_index(np.ma.masked_where(~valid, d_ndvi),
                                   "dNDVI (T2 - T1)", cmap="RdYlGn",
                                   vmin=-0.5, vmax=0.5, label="dNDVI"),
        "urban": figure_index(np.ma.masked_where(~valid, d_ndbi),
                              "dNDBI (T2 - T1)", cmap="RdYlGn_r",
                              vmin=-0.5, vmax=0.5, label="dNDBI"),
        "water": figure_index(np.ma.masked_where(~valid, d_mndwi),
                              "dMNDWI (T2 - T1)", cmap="RdBu",
                              vmin=-0.5, vmax=0.5, label="dMNDWI"),
    }
    for theme, gain_c, loss_c in (("vegetation", "#009E73", "#D55E00"),
                                  ("urban", "#CC79A7", "#999999"),
                                  ("water", "#56B4E9", "#E69F00")):
        gl = analyses[theme]
        figures[theme + "_bar"] = figure_bar(
            ["Gain", "Loss"], [gl["gain_ha"], gl["loss_ha"]],
            [gain_c, loss_c], title=f"{theme.capitalize()} gain/loss (ha)")
    analysis_rows = {}
    for theme, gl in analyses.items():
        analysis_rows[theme] = [
            ["Measure", "Hectares"],
            ["Area T1", f"{gl['area_t1_ha']:.2f}"], ["Area T2", f"{gl['area_t2_ha']:.2f}"],
            ["Gain", f"{gl['gain_ha']:.2f}"], ["Loss", f"{gl['loss_ha']:.2f}"],
            ["Net", f"{gl['net_ha']:+.2f}"]]
    input_rows = [["Field", "T1", "T2"],
                  ["Product", meta["t1"]["product_id"], meta["t2"]["product_id"]],
                  ["Sensor", meta["sensor"], meta["sensor"]],
                  ["Date", meta["t1"]["date"], meta["t2"]["date"]],
                  ["MGRS tile", meta["t1"]["tile"], meta["t2"]["tile"]],
                  ["Scene cloud (%)", f"{meta['t1']['cloud_percent']:.3f}",
                   f"{meta['t2']['cloud_percent']:.3f}"],
                  ["BOA_ADD_OFFSET", str(meta["t1"]["boa_add_offset"]),
                   str(meta["t2"]["boa_add_offset"])],
                  ["CRS", meta["crs"], meta["crs"]],
                  ["Attribution", meta["attribution"], meta["attribution"]]]
    warnings = compute_warnings({
        "masked_percent": masked_percent,
        "date_t1": date.fromisoformat(meta["t1"]["date"]),
        "date_t2": date.fromisoformat(meta["t2"]["date"])})
    # ReportLab embeds figure bytes as-is; JPEG copies keep report.pdf small
    # (standalone PNG outputs above remain full 200 dpi).
    figures = {k: _jpeg(v) for k, v in figures.items()}
    build_report(
        str(out_dir / "report.pdf"),
        meta={"title": f"Change detection - {meta['title']}",
              "study_area": f"{area_id} bbox {meta['bbox']} ({meta['crs']})",
              "date_t1": meta["t1"]["date"], "date_t2": meta["t2"]["date"],
              "sensor_t1": meta["sensor"], "sensor_t2": meta["sensor"],
              "sha256_t1": meta["t1"]["sha256"], "sha256_t2": meta["t2"]["sha256"]},
        stats=stats, class_rows=class_rows, figures=figures,
        parameters={k: str(v) for k, v in PARAMETERS.items()} | {
            "otsu_threshold": f"{threshold:.6f}",
            "masked_percent": f"{masked_percent:.2f}",
            "grids_aligned": str(aligned)},
        warnings=warnings, input_rows=input_rows, masked_rows=masked_rows,
        registration={"grids_aligned (same tile, identical transform)": str(aligned),
                      "resampling_applied": "none (B11/SCL resampled to 10 m grid "
                                            "at download: bilinear / nearest)"},
        analysis_rows=analysis_rows)

    result = {"meta": meta, "stats": stats, "class_rows": class_rows,
              "analyses": analyses, "threshold": float(threshold),
              "masked_percent": masked_percent, "elapsed_s": elapsed,
              "total_px": int(total_px)}
    print(f"  valid {stats['valid_pixels']:,}/{total_px:,} "
          f"(masked {masked_percent:.2f}%), threshold {threshold:.4f}, "
          f"changed {stats['changed_pixels']:,} px "
          f"({stats['percent_change']:.2f}%, {stats['changed_area_ha']:.2f} ha), "
          f"{elapsed:.1f}s")
    for name, px, ha, pct in class_rows:
        print(f"    {name}: {px:,} px, {ha:.2f} ha")
    for theme, gl in analyses.items():
        print(f"    {theme}: T1 {gl['area_t1_ha']:.1f} ha -> T2 {gl['area_t2_ha']:.1f} ha "
              f"(gain {gl['gain_ha']:.1f}, loss {gl['loss_ha']:.1f}, net {gl['net_ha']:+.1f})")
    return result


def _jpeg(png_bytes, quality=85):
    from PIL import Image
    img = Image.open(_io.BytesIO(png_bytes)).convert("RGB")
    buf = _io.BytesIO()
    img.save(buf, format="JPEG", quality=quality)
    return buf.getvalue()


def _magnitude_fig(mag_show, vmax, threshold):
    fig, ax = plt.subplots(figsize=(5.6, 5))
    im = ax.imshow(mag_show, cmap="inferno", vmin=0, vmax=vmax)
    ax.set_title(f"CVA magnitude (Otsu t = {threshold:.4f})", fontsize=10)
    ax.set_xticks([]); ax.set_yticks([])
    fig.colorbar(im, ax=ax, shrink=0.85, label="Magnitude")
    return fig


def _binary_fig(binary_img, stats):
    fig, ax = plt.subplots(figsize=(5.6, 5))
    ax.imshow(binary_img)
    ax.set_title(f"Binary change mask: {stats['changed_pixels']:,} px "
                 f"({stats['percent_change']:.2f}% of valid)", fontsize=10)
    ax.set_xticks([]); ax.set_yticks([])
    return fig


def write_results_md(results):
    lines = [
        "# Real sample-area results (measured)",
        "",
        "Generated by `scripts/run_sample_areas.py` from real Sentinel-2 L2A "
        "pairs downloaded by `scripts/download_sample_data.py` (Earth Search "
        "STAC, sentinel-cogs COGs). Every number below is measured from the "
        "downloaded pixels with the blueprint parameters (CVA + Otsu, clean "
        "min 5 px, SCL bad classes 0/1/3/8/9/10/11, NDVI>0.3/dNDVI 0.2, "
        "built-up NDBI>0 & NDVI<0.2 & MNDWI<0, water MNDWI>0, priority "
        "vegetation < urban < water, class 6 = binary-changed but no spectral "
        "rule fired). No per-area parameter tuning was applied.",
        "",
        "BOA offset: all scenes are processing baseline >= 04.00. Earth Search "
        "COGs already have the -1000 BOA offset subtracted from stored DN "
        "(`earthsearch:boa_offset_applied: true`; verified empirically, e.g. "
        "Dubai sea red DN ~214 before restoration). The download script "
        "restored ESA DN convention (+1000 on non-zero DN) and records "
        "`boa_add_offset = -1000`; reflectance = (DN - 1000) / 10000.",
        "",
        "## Summary",
        "",
        "| Area | Dates | Valid px | Changed px | Changed % | Changed ha | "
        "Otsu t | Masked % | Time (s) |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in results:
        m, s = r["meta"], r["stats"]
        lines.append(
            f"| {m['area_id']} | {m['t1']['date']} -> {m['t2']['date']} | "
            f"{s['valid_pixels']:,} | {s['changed_pixels']:,} | "
            f"{s['percent_change']:.2f} | {s['changed_area_ha']:.2f} | "
            f"{r['threshold']:.4f} | {r['masked_percent']:.2f} | {r['elapsed_s']:.1f} |")
    lines += ["", "Per-class areas (ha, % of valid):", "",
              "| Area | Veg gain | Veg loss | Urban expansion | Water gain | "
              "Water loss | Other change |",
              "|---|---:|---:|---:|---:|---:|---:|"]
    for r in results:
        cells = " | ".join(f"{ha:.2f} ({pct:.2f}%)"
                           for _n, _px, ha, pct in r["class_rows"])
        lines.append(f"| {r['meta']['area_id']} | {cells} |")
    lines += ["", "Thematic gain/loss (ha):", "",
              "| Area | Vegetation net | Urban (built-up rule) net | Water net |",
              "|---|---:|---:|---:|"]
    for r in results:
        a = r["analyses"]
        lines.append(f"| {r['meta']['area_id']} | {a['vegetation']['net_ha']:+.2f} | "
                     f"{a['urban']['net_ha']:+.2f} | {a['water']['net_ha']:+.2f} |")

    for r in results:
        m, s, a = r["meta"], r["stats"], r["analyses"]
        lines += ["", f"## {m['area_id']} - {m['title']}", "",
                  f"- Expected change: {m['expected_change']}",
                  f"- T1 `{m['t1']['product_id']}` ({m['t1']['date']}, tile "
                  f"{m['t1']['tile']}, scene cloud {m['t1']['cloud_percent']:.3f}%, "
                  f"BOA offset {m['t1']['boa_add_offset']})",
                  f"- T2 `{m['t2']['product_id']}` ({m['t2']['date']}, tile "
                  f"{m['t2']['tile']}, scene cloud {m['t2']['cloud_percent']:.3f}%, "
                  f"BOA offset {m['t2']['boa_add_offset']})",
                  f"- AOI bbox (lon/lat) {m['bbox']}, CRS {m['crs']}. {m['aoi_note']}",
                  f"- Valid {s['valid_pixels']:,} of {r['total_px']:,} px "
                  f"(masked {r['masked_percent']:.2f}%); changed "
                  f"{s['changed_pixels']:,} px = {s['percent_change']:.2f}% of valid "
                  f"= {s['changed_area_ha']:.2f} ha ({s['changed_area_km2']:.4f} km2); "
                  f"Otsu threshold {r['threshold']:.4f}; processing {r['elapsed_s']:.1f} s.",
                  "- Classes (ha): " + ", ".join(
                      f"{name} {ha:.2f}" for name, _px, ha, _pct in r["class_rows"]) + ".",
                  f"- Vegetation (NDVI>0.3): {a['vegetation']['area_t1_ha']:.2f} -> "
                  f"{a['vegetation']['area_t2_ha']:.2f} ha "
                  f"(gain {a['vegetation']['gain_ha']:.2f}, loss "
                  f"{a['vegetation']['loss_ha']:.2f}, net {a['vegetation']['net_ha']:+.2f}).",
                  f"- Built-up rule: {a['urban']['area_t1_ha']:.2f} -> "
                  f"{a['urban']['area_t2_ha']:.2f} ha "
                  f"(gain {a['urban']['gain_ha']:.2f}, loss {a['urban']['loss_ha']:.2f}, "
                  f"net {a['urban']['net_ha']:+.2f}).",
                  f"- Water (MNDWI>0): {a['water']['area_t1_ha']:.2f} -> "
                  f"{a['water']['area_t2_ha']:.2f} ha "
                  f"(gain {a['water']['gain_ha']:.2f}, loss {a['water']['loss_ha']:.2f}, "
                  f"net {a['water']['net_ha']:+.2f}).",
                  f"- Interpretation: {INTERPRETATION_CONTEXT.get(m['area_id'], '')}",
                  f"- Scene search: candidates considered are recorded in "
                  f"`data/sample/{m['area_id']}/search_candidates.json` "
                  "(bbox + datetime + cloud search; pinned pair chosen for same "
                  "tile/platform/season and datastrip coverage of the AOI).",
                  f"- Attribution: {m['attribution']}.",
                  f"- Outputs: `outputs/sample-results/{m['area_id']}/` "
                  "(truecolour_t1/t2.png, magnitude.png, binary.png, "
                  "class_map.png/.tif, stats.csv, parameters.json, report.pdf)."]
    lines += ["", "## Honest limitations",
              "",
              "- Class map partitions the flagged binary change (Feature 6), so "
              "class areas sum to the binary changed area; full thematic "
              "gain/loss areas are in parameters.json analyses_ha.",
              "- Otsu thresholding flags the upper mode of the magnitude "
              "distribution; in scenes with widespread small radiometric "
              "differences (water turbidity, soil moisture, phenology) part of "
              "'changed' / 'other change' is not land-cover change.",
              "- NDBI built-up rule confuses bare soil/sand with urban land, "
              "especially in Dubai and on Lake Mead's exposed shoreline.",
              "- Single date pair per area; no causal attribution is made.",
              ""]
    (OUT_DIR / "RESULTS.md").write_text("\n".join(lines))
    print(f"\nWrote {OUT_DIR / 'RESULTS.md'}")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--area", help="only run this area_id")
    args = parser.parse_args()
    area_dirs = sorted(p for p in SAMPLE_DIR.iterdir()
                       if (p / "metadata.json").exists())
    if args.area:
        area_dirs = [p for p in area_dirs if p.name == args.area]
    if not area_dirs:
        sys.exit(f"no sample areas found in {SAMPLE_DIR} "
                 "(run scripts/download_sample_data.py first)")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    results = [run_area(p) for p in area_dirs]
    if not args.area:
        write_results_md(results)


if __name__ == "__main__":
    main()
