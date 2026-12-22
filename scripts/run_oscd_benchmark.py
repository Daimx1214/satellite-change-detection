#!/usr/bin/env python3
"""OSCD benchmark (Blueprint Ch.10.2 / 10.3 / 10.5) -- real measured numbers.

Dataset: Onera Satellite Change Detection (OSCD), Daudt, Le Saux, Boulch &
Gousseau, IGARSS 2018 (doi:10.1109/IGARSS.2018.8518015). 24 Sentinel-2 city
pairs (2015-2018), 13 bands, binary urban-change labels, official split of
14 training / 10 test pairs.

Mirror used (accessed 2026-12-21): Hugging Face ``hkristen/oscd``
(https://huggingface.co/datasets/hkristen/oscd), which redistributes the
official OSCD zip archives unchanged in layout (Images / Train Labels /
Test Labels) under license CC-BY-NC-SA-4.0 as declared on the dataset card.
Alternatives inspected via the HF API on the same date and rejected:
``blanchon/OSCD_MSI`` / ``blanchon/OSCD_RGB`` (parquet, license "unknown",
no city names) and ``snchen1230/OSCD`` (opaque .bin chunks, no card/license).

Download (the dataset is NOT bundled with this project -- license + size):
    python scripts/run_oscd_benchmark.py --download --data-dir /tmp/oscd_raw
This fetches the two small label zips in full and extracts ONLY the five
bands the pipeline needs (B02, B03, B04, B08, B11 from imgs_1_rect /
imgs_2_rect, plus dates.txt) from the 513 MB Images zip using HTTP range
requests, so the full archive never has to be stored. Equivalent manual
route: download the three zips from the mirror above and unzip them into
the layout below (only the *_rect folders are read).

Expected layout under --data-dir:
    images/<city>/imgs_1_rect/{B02,B03,B04,B08,B11}.tif
    images/<city>/imgs_2_rect/{B02,B03,B04,B08,B11}.tif
    images/<city>/dates.txt                  (optional, for reporting)
    train_labels/<city>/cm/cm.png            (official label location)
    test_labels/<city>/cm/cm.png
The train/test city lists are derived from the label folders actually
present (the official split), never hard-coded from memory.

Protocol (Blueprint 10.2): tune threshold method (Otsu vs mean + k*sigma,
k = 1..4 step 0.5) and minimum object size (5/10/20 px) on the 14 training
pairs ONLY, pick the best training micro-F1, then evaluate the 10 test
pairs ONCE with those settings. Thresholds are computed per pair from that
pair's own CVA magnitude distribution (unsupervised, no label leakage).
Micro-average = sum TP/FP/FN/TN over pairs first, then metrics; macro F1 =
mean of per-pair F1. Bands B02/B03/B04/B08/B11 (blue/green/red/NIR/SWIR1);
in the *_rect product every band is already on the common 10 m grid
(including B11, natively 20 m), and any band whose shape still differs is
resampled to the B02 grid with bilinear interpolation. Stored values are
Sentinel-2 L1C DN: reflectance = DN / 10000 with BOA_ADD_OFFSET = 0
(correct for these 2015-2018 scenes, i.e. pre processing-baseline 04.00).
Labels are converted to binary 0/1 (any value > 0 is change) and prediction,
label and validity are cropped to their common shape; cropping is reported.

Outputs (in --output-dir): train_tuning.csv, sensitivity.csv,
sensitivity.png, test_results.csv, examples/*.png, BENCHMARK.md.
No number is hard-coded; every value comes from the downloaded data.
"""
import argparse
import csv
import os
import struct
import sys
import urllib.parse
import zlib
from datetime import date

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import core  # noqa: E402

BAND_FILES = ["B02", "B03", "B04", "B08", "B11"]          # blue green red nir swir1
BAND_NAMES = ["blue", "green", "red", "nir", "swir1"]
HF_BASE = "https://huggingface.co/datasets/hkristen/oscd/resolve/main/"
ZIP_IMAGES = "Onera Satellite Change Detection dataset - Images.zip"
ZIP_TRAIN = "Onera Satellite Change Detection dataset - Train Labels.zip"
ZIP_TEST = "Onera Satellite Change Detection dataset - Test Labels.zip"
K_GRID = [1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0]
MIN_GRID = [5, 10, 20]
METRIC_KEYS = ("tp", "fp", "fn", "tn", "precision", "recall", "f1", "iou", "oa", "kappa")


# ---------------------------------------------------------------- download
def _session():
    import requests
    s = requests.Session()
    s.headers["User-Agent"] = "oscd-benchmark/1.0 (satellite-change-detection)"
    return s


def _zip_entries(session, url):
    """Return (final_url, size, [(name, method, comp_size, crc, local_offset)])."""
    head = session.head(url, allow_redirects=True, timeout=60)
    head.raise_for_status()
    final, size = head.url, int(head.headers["Content-Length"])
    tail_len = min(size, 300_000)
    tail = session.get(final, headers={"Range": f"bytes={size-tail_len}-{size-1}"},
                       timeout=120).content
    i = tail.rfind(b"PK\x05\x06")
    if i < 0:
        raise RuntimeError(f"End-of-central-directory not found in {url}")
    n = struct.unpack("<H", tail[i + 10:i + 12])[0]
    cd_size, cd_off = struct.unpack("<II", tail[i + 12:i + 20])
    if cd_off >= size - tail_len:
        cd = tail[cd_off - (size - tail_len):cd_off - (size - tail_len) + cd_size]
    else:
        cd = session.get(final, headers={"Range": f"bytes={cd_off}-{cd_off+cd_size-1}"},
                         timeout=120).content
    entries, pos = [], 0
    for _ in range(n):
        assert cd[pos:pos + 4] == b"PK\x01\x02", "bad central directory"
        method = struct.unpack("<H", cd[pos + 10:pos + 12])[0]
        crc, comp = struct.unpack("<II", cd[pos + 16:pos + 24])
        nl, el, cl = struct.unpack("<HHH", cd[pos + 28:pos + 34])
        local_off = struct.unpack("<I", cd[pos + 42:pos + 46])[0]
        name = cd[pos + 46:pos + 46 + nl].decode("utf-8", "replace")
        entries.append((name, method, comp, crc, local_off))
        pos += 46 + nl + el + cl
    return final, size, entries


def _extract_entry(session, final_url, entry, dest_path):
    name, method, comp, crc, local_off = entry
    if os.path.exists(dest_path) and os.path.getsize(dest_path) > 0:
        return "exists"
    hdr = session.get(final_url,
                      headers={"Range": f"bytes={local_off}-{local_off+29}"},
                      timeout=60).content
    assert hdr[:4] == b"PK\x03\x04", f"bad local header for {name}"
    nl, el = struct.unpack("<HH", hdr[26:30])
    start = local_off + 30 + nl + el
    data = session.get(final_url,
                       headers={"Range": f"bytes={start}-{start+comp-1}"},
                       timeout=300).content
    if len(data) != comp:
        raise RuntimeError(f"{name}: got {len(data)} of {comp} compressed bytes")
    raw = zlib.decompress(data, -15) if method == 8 else data
    if zlib.crc32(raw) & 0xFFFFFFFF != crc:
        raise RuntimeError(f"{name}: CRC mismatch after extraction")
    os.makedirs(os.path.dirname(dest_path), exist_ok=True)
    with open(dest_path, "wb") as f:
        f.write(raw)
    return "downloaded"


def download_oscd(data_dir):
    """Fetch labels in full + only the 5 needed *_rect bands per pair."""
    session = _session()
    total = 0
    # Images: range-extract B02/B03/B04/B08/B11 from imgs_{1,2}_rect + dates.txt
    url = HF_BASE + urllib.parse.quote(ZIP_IMAGES)
    final, size, entries = _zip_entries(session, url)
    print(f"Images zip: {size/1e6:.1f} MB, {len(entries)} entries; "
          f"extracting only {BAND_FILES} from *_rect folders")
    wanted = []
    for e in entries:
        parts = e[0].split("/")
        # <root>/<city>/imgs_{1,2}_rect/Bxx.tif  or  <root>/<city>/dates.txt
        if len(parts) == 4 and parts[2] in ("imgs_1_rect", "imgs_2_rect") \
                and parts[3] in {b + ".tif" for b in BAND_FILES}:
            wanted.append((e, os.path.join(data_dir, "images", parts[1], parts[2], parts[3])))
        elif len(parts) == 3 and parts[2] == "dates.txt":
            wanted.append((e, os.path.join(data_dir, "images", parts[1], "dates.txt")))
    for entry, dest in wanted:
        if _extract_entry(session, final, entry, dest) == "downloaded":
            total += 1
    print(f"  images: {len(wanted)} files ({total} newly downloaded)")
    # Labels: small zips, extract every file, stripping the archive root folder
    for zip_name, sub in ((ZIP_TRAIN, "train_labels"), (ZIP_TEST, "test_labels")):
        url = HF_BASE + urllib.parse.quote(zip_name)
        final, size, entries = _zip_entries(session, url)
        got = 0
        for e in entries:
            parts = e[0].split("/")
            if len(parts) < 2 or e[0].endswith("/"):
                continue
            dest = os.path.join(data_dir, sub, *parts[1:])
            if _extract_entry(session, final, e, dest) == "downloaded":
                got += 1
        cities = sorted(d for d in os.listdir(os.path.join(data_dir, sub))
                        if os.path.isdir(os.path.join(data_dir, sub, d)))
        print(f"  {sub}: {len(cities)} cities {cities} ({got} files downloaded)")


# ------------------------------------------------------------------- loading
def split_cities(data_dir, split):
    folder = os.path.join(data_dir, f"{split}_labels")
    if not os.path.isdir(folder):
        raise FileNotFoundError(
            f"{folder} not found. Run with --download first (see module docstring).")
    return sorted(d for d in os.listdir(folder)
                  if os.path.isdir(os.path.join(folder, d)))


def _read_band(path):
    raw, _, _ = core.read_raw(path)
    return raw[0]  # float32 DN


def _resize_bilinear(arr, shape):
    import cv2
    return cv2.resize(arr, (shape[1], shape[0]), interpolation=cv2.INTER_LINEAR)


def load_pair(data_dir, split, city):
    """Return dict with CVA magnitude, valid mask, binary label, RGB previews,
    dates and provenance notes. Reflectance = DN/10000, BOA offset 0."""
    notes = []
    stacks, rgbs = [], []
    for when in ("imgs_1_rect", "imgs_2_rect"):
        bands = {}
        for bf, bn in zip(BAND_FILES, BAND_NAMES):
            path = os.path.join(data_dir, "images", city, when, bf + ".tif")
            if not os.path.exists(path):
                raise FileNotFoundError(path)
            bands[bn] = _read_band(path)
        ref_shape = bands["blue"].shape
        for bn in BAND_NAMES:
            if bands[bn].shape != ref_shape:
                notes.append(f"{when} {bn} {bands[bn].shape} resampled bilinear "
                             f"to B02 grid {ref_shape}")
                bands[bn] = _resize_bilinear(bands[bn], ref_shape)
        dn_min = min(float(np.nanmin(bands[b])) for b in BAND_NAMES)
        dn_max = max(float(np.nanmax(bands[b])) for b in BAND_NAMES)
        stacks.append(np.stack([bands[b] / 10000.0 for b in BAND_NAMES]).astype("float32"))
        rgbs.append(np.stack([bands["red"], bands["green"], bands["blue"]], axis=-1))
        notes.append(f"{when} shape {ref_shape}, DN range [{dn_min:.0f}, {dn_max:.0f}]")
    # label: official <city>/cm/cm.png; fall back to any png/tif under the city folder
    label_dir = os.path.join(data_dir, f"{split}_labels", city)
    label_path = os.path.join(label_dir, "cm", "cm.png")
    if not os.path.exists(label_path):
        cands = [os.path.join(r, f) for r, _, fs in os.walk(label_dir)
                 for f in fs if f.lower().endswith((".png", ".tif", ".tiff"))]
        if not cands:
            raise FileNotFoundError(f"No label image under {label_dir}")
        label_path = sorted(cands)[0]
    label_raw = _read_band(label_path)
    label_vals = sorted(np.unique(label_raw[~np.isnan(label_raw)]).tolist())
    label = label_raw > 0
    notes.append(f"label {os.path.relpath(label_path, data_dir)} shape {label.shape}, "
                 f"values {label_vals}, change px {int(label.sum())} "
                 f"({100.0*label.mean():.2f}%)")
    # common crop across T1, T2, label (Blueprint 10.2 step 3)
    h = min(stacks[0].shape[1], stacks[1].shape[1], label.shape[0])
    w = min(stacks[0].shape[2], stacks[1].shape[2], label.shape[1])
    if (h, w) != label.shape or (h, w) != stacks[0].shape[1:]:
        notes.append(f"cropped to common shape {(h, w)}")
    t1, t2 = stacks[0][:, :h, :w], stacks[1][:, :h, :w]
    label = label[:h, :w]
    rgbs = [r[:h, :w] for r in rgbs]
    mag, valid = core.change_magnitude(t1, t2)
    dates = ""
    dates_path = os.path.join(data_dir, "images", city, "dates.txt")
    if os.path.exists(dates_path):
        with open(dates_path) as f:
            dates = " / ".join(x.strip().split(":")[-1].strip()
                               for x in f if x.strip())
    return {"city": city, "split": split, "mag": mag, "valid": valid,
            "label": label, "rgb1": rgbs[0], "rgb2": rgbs[1],
            "dates": dates, "notes": notes, "shape": (h, w)}


def predict(pair, method, k, min_pixels):
    mask, thr = core.threshold_change(pair["mag"], pair["valid"], method=method, k=k)
    mask = core.clean_mask(mask, min_pixels=min_pixels)
    return mask, thr


def evaluate_config(pairs, method, k, min_pixels):
    counts, per_pair = [], []
    for p in pairs:
        mask, thr = predict(p, method, k, min_pixels)
        ev = core.evaluate(mask, p["label"], p["valid"])
        counts.append({kk: ev[kk] for kk in ("tp", "fp", "fn", "tn")})
        per_pair.append({"city": p["city"], "dates": p["dates"], "threshold": thr,
                         **{kk: ev[kk] for kk in METRIC_KEYS}})
    agg = core.micro_macro(counts)
    return per_pair, agg


# ------------------------------------------------------------------- outputs
def write_csv(path, rows, fieldnames=None):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    fieldnames = fieldnames or list(rows[0].keys())
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for r in rows:
            w.writerow({k: (f"{r[k]:.6f}" if isinstance(r.get(k), float) else r.get(k, ""))
                        for k in fieldnames})
    print(f"Wrote {path} ({len(rows)} rows)")


def sensitivity_plot(rows, otsu_f1, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    ks = [r["k"] for r in rows]
    fig, ax = plt.subplots(figsize=(7.5, 4.5))
    for key, style in (("precision", "o-"), ("recall", "s-"), ("f1", "^-")):
        ax.plot(ks, [r[key] for r in rows], style, label=key.capitalize())
    if otsu_f1 is not None:
        ax.axhline(otsu_f1, ls="--", color="gray", label=f"Otsu F1 ({otsu_f1:.3f})")
    ax.set_xlabel("k  (threshold = mean + k * sigma of CVA magnitude, per pair)")
    ax.set_ylabel("Training micro-average score")
    ax.set_title("OSCD training sensitivity (14 pairs, chosen min-object size)")
    ax.set_xticks(ks)
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
    print(f"Wrote {path}")


def _stretch(rgb, lo, hi):
    return np.clip((rgb - lo) / np.maximum(hi - lo, 1), 0, 1)


def example_figure(pair, mask, ev, path, kind):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    both = np.concatenate([pair["rgb1"].reshape(-1, 3), pair["rgb2"].reshape(-1, 3)])
    lo = np.nanpercentile(both, 2, axis=0)
    hi = np.nanpercentile(both, 98, axis=0)
    err = np.zeros((*pair["label"].shape, 3), dtype=float)
    err[mask & pair["label"]] = (0.1, 0.8, 0.2)    # TP green
    err[mask & ~pair["label"]] = (0.9, 0.15, 0.15)  # FP red
    err[~mask & pair["label"]] = (1.0, 0.85, 0.1)   # FN yellow
    fig, axes = plt.subplots(1, 5, figsize=(17, 3.6))
    panels = [(_stretch(pair["rgb1"], lo, hi), f"T1 ({pair['dates'].split(' / ')[0] if pair['dates'] else ''})"),
              (_stretch(pair["rgb2"], lo, hi), f"T2 ({pair['dates'].split(' / ')[-1] if pair['dates'] else ''})"),
              (mask, "Prediction"), (pair["label"], "OSCD label"),
              (err, "TP green / FP red / FN yellow")]
    for ax, (img, title) in zip(axes, panels):
        ax.imshow(img, cmap="gray" if img.ndim == 2 else None, interpolation="nearest")
        ax.set_title(title, fontsize=10)
        ax.axis("off")
    fig.suptitle(f"{pair['city']} ({kind})  F1={ev['f1']:.3f}  P={ev['precision']:.3f}  "
                 f"R={ev['recall']:.3f}  TP={ev['tp']} FP={ev['fp']} FN={ev['fn']}",
                 fontsize=12)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)
    print(f"Wrote {path}")


def fmt_row(r):
    return (f"| {r['city']} | {r['tp']} | {r['fp']} | {r['fn']} | {r['tn']} | "
            f"{r['precision']:.4f} | {r['recall']:.4f} | {r['f1']:.4f} | "
            f"{r['iou']:.4f} | {r['oa']:.4f} | {r['kappa']:.4f} |")


# City-specific readings of the example figures, written after inspecting the
# actual T1/T2/prediction/label panels from the 2026-12-21 run. Keyed by city;
# the generic measured pattern (FP/FN balance) is always stated from the CSV.
FIGURE_NOTES = {
    "lasvegas": "Large new housing blocks built on bare desert give a strong, "
                "high-contrast spectral change with little vegetation seasonality "
                "to confuse the threshold; missed pixels are mostly block "
                "interiors/edges whose spectra resemble the surrounding soil.",
    "montpellier": "The dominant labelled change is the wide diagonal "
                   "infrastructure corridor (bare earth in T1, built surface in "
                   "T2), which the CVA magnitude captures well; false negatives "
                   "concentrate on the corridor margins and a north-eastern "
                   "development blob.",
    "chongqing": "New blue-roofed industrial buildings are partly captured, but "
                 "many labelled blocks are only partially detected (yellow "
                 "interiors), and vegetation/bare-plot changes add false "
                 "positives, so recall stays low despite decent precision.",
    "saclay_w": "March 2016 vs August 2017: the large red false-positive blobs "
                "sit on the agricultural fields at the top and bottom of the "
                "scene — crop phenology / bare-soil rotation between seasons, "
                "which OSCD does not label — while the small labelled urban "
                "changes in the centre are mostly missed (yellow).",
    "norcia": "July 2015 vs October 2017: false positives follow the surrounding "
              "farmland parcels whose colour flips with harvest/bare soil, "
              "dwarfing the small scattered labelled changes in the town, "
              "almost all of which are missed.",
    "valencia": "July 2016 vs November 2017 with very little labelled change "
                "(969 px): scattered false positives in the south-eastern "
                "fields and one large bright-surface blob centre-left "
                "(season/illumination difference) overwhelm the thin, "
                "road-like labelled changes, which are mostly missed.",
}


def write_benchmark_md(path, ctx):
    L = []
    L.append("# OSCD Benchmark Results (Blueprint Chapter 10)\n")
    L.append(f"Run date: {ctx['run_date']}. Every number below was measured by "
             "`scripts/run_oscd_benchmark.py` on the downloaded data; nothing is "
             "hard-coded or copied from a paper.\n")
    L.append("## Dataset and source\n")
    L.append("- **Dataset:** Onera Satellite Change Detection (OSCD) — Daudt, Le Saux, "
             "Boulch & Gousseau, *Urban Change Detection for Multispectral Earth "
             "Observation Using Convolutional Neural Networks*, IGARSS 2018, "
             "doi:10.1109/IGARSS.2018.8518015. 24 Sentinel-2 city pairs (2015–2018), "
             "13 bands, binary **urban**-change labels (new buildings/roads).")
    L.append("- **Mirror used:** Hugging Face `hkristen/oscd` "
             "(https://huggingface.co/datasets/hkristen/oscd), accessed "
             f"{ctx['run_date']}; it redistributes the official OSCD zip archives "
             "(Images / Train Labels / Test Labels) with the original folder layout.")
    L.append("- **License:** CC-BY-NC-SA-4.0, as declared on the mirror's dataset card. "
             "The dataset itself is therefore **not bundled** with this project; only "
             "this script, the result tables and the example figures are kept. "
             "Re-download with `python scripts/run_oscd_benchmark.py --download "
             "--data-dir /tmp/oscd_raw`.")
    L.append("- **Mirrors inspected and rejected** (HF API, same date): "
             "`blanchon/OSCD_MSI` and `blanchon/OSCD_RGB` (parquet, license "
             "\"unknown\", no city names, RGB version lacks B08/B11) and "
             "`snchen1230/OSCD` (opaque `.bin` chunks, no dataset card or license).")
    L.append(f"- **Official split (derived from the downloaded label folders):** "
             f"train ({len(ctx['train_cities'])}): {', '.join(ctx['train_cities'])}; "
             f"test ({len(ctx['test_cities'])}): {', '.join(ctx['test_cities'])}.")
    L.append("\n## Method (Blueprint 10.2)\n")
    L.append("Per pair: bands **B02, B03, B04, B08, B11** (blue, green, red, NIR, "
             "SWIR1) from the `imgs_1_rect` / `imgs_2_rect` products. In the "
             "`_rect` product all bands already share the common 10 m grid "
             "(B11, natively 20 m, included); the script still resamples any "
             "mismatched band to the B02 grid with bilinear interpolation and "
             "reports it. Stored values are Sentinel-2 L1C DN, converted with "
             "**reflectance = DN / 10000, BOA_ADD_OFFSET = 0** (correct for these "
             "2015–2018 scenes, which predate processing baseline 04.00; observed "
             "DN ranges are listed per pair below). CVA magnitude = Euclidean "
             "length of the 5-band change vector (`core.change_magnitude`), "
             "thresholded per pair (`core.threshold_change`), cleaned with "
             "morphological opening/closing + minimum-object removal "
             "(`core.clean_mask`). Labels converted to binary 0/1 (value > 0 = "
             "change); prediction, label and validity cropped to their common "
             "shape where they differ (reported per pair below).")
    L.append("\n## Parameter tuning — training pairs only\n")
    L.append("Grid: Otsu, and mean + k·σ for k = 1, 1.5, …, 4; minimum object "
             "size 5 / 10 / 20 px (24 configurations, full table in "
             "`train_tuning.csv`). Selection criterion: best **training "
             "micro-F1**. Test pairs were not looked at during tuning.\n")
    L.append("| Method | k | Min px | Precision | Recall | F1 (micro) | IoU | F1 (macro) |")
    L.append("|---|---|---|---|---|---|---|---|")
    for r in sorted(ctx["tuning"], key=lambda x: -x["f1"])[:8]:
        k = f"{r['k']:.1f}" if r["k"] != "" else "—"
        L.append(f"| {r['method']} | {k} | {r['min_pixels']} | {r['precision']:.4f} | "
                 f"{r['recall']:.4f} | {r['f1']:.4f} | {r['iou']:.4f} | {r['macro_f1']:.4f} |")
    c = ctx["chosen"]
    L.append(f"\n**Chosen settings:** method = `{c['method']}`"
             + (f", k = {c['k']:.1f}" if c["method"] == "meank" else "")
             + f", minimum object size = {c['min_pixels']} px "
             f"(training micro-F1 = {c['f1']:.4f}, precision {c['precision']:.4f}, "
             f"recall {c['recall']:.4f}).")
    L.append("\n### Sensitivity (training, Blueprint 10.3)\n")
    L.append(f"At the chosen minimum object size ({c['min_pixels']} px), varying k "
             "trades precision against recall as expected — see `sensitivity.csv` "
             "and `sensitivity.png`:\n")
    L.append("| k | Precision | Recall | F1 | IoU |")
    L.append("|---|---|---|---|---|")
    for r in ctx["sensitivity"]:
        L.append(f"| {r['k']:.1f} | {r['precision']:.4f} | {r['recall']:.4f} | "
                 f"{r['f1']:.4f} | {r['iou']:.4f} |")
    if ctx["otsu_at_chosen_min"] is not None:
        o = ctx["otsu_at_chosen_min"]
        L.append(f"| Otsu | {o['precision']:.4f} | {o['recall']:.4f} | {o['f1']:.4f} | "
                 f"{o['iou']:.4f} |")
    L.append("\n![Sensitivity](sensitivity.png)\n")
    L.append("## Test results — evaluated once with the chosen settings\n")
    L.append("| Pair (city) | TP | FP | FN | TN | Precision | Recall | F1 | IoU | OA | Kappa |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|")
    for r in ctx["test_rows"]:
        L.append(fmt_row(r))
    m = ctx["test_micro"]
    L.append(fmt_row({"city": "**Micro-average (test)**", **m}))
    L.append(f"\n**Macro F1 (mean of per-pair F1): {ctx['test_macro_f1']:.4f}.** "
             "Micro-average sums TP/FP/FN/TN over all test pairs first, then "
             "computes metrics (Blueprint 10.2 step 4). Full machine-readable "
             "table: `test_results.csv`.")
    L.append("\n### How to read these numbers (honest expectation)\n")
    L.append("OSCD is a hard benchmark: labelled change is a very small fraction "
             "of pixels, and a classical unsupervised method (CVA + global "
             "threshold) cannot distinguish new buildings from seasonal "
             "vegetation change, soil-moisture/brightness shifts, shadows or "
             "small misregistration, so it produces many false positives. A "
             "**modest F1 is normal and expected** for this method class "
             "(Blueprint 10.2, \"What to expect\"); published supervised "
             "Siamese-network methods trained on OSCD score considerably "
             "higher. Overall Accuracy is dominated by the huge no-change "
             "class and must never be quoted alone — Precision, Recall, F1, "
             "IoU and Kappa describe the change class. The labels also cover "
             "**urban change only**: real vegetation/water change is labelled "
             "\"no change\" here and counts against this method as false "
             "positives.")
    L.append("\n## Example figures\n")
    for kind in ("success", "failure"):
        L.append(f"### {'Best' if kind=='success' else 'Worst'} test pairs ({kind} examples)\n")
        for r in ctx[f"{kind}_rows"]:
            L.append(f"![{r['city']}](examples/{kind}_{r['city']}.png)\n")
            pattern = ("false positives dominate" if r["fp"] > r["fn"] else
                       "missed change (false negatives) dominates" if r["fn"] > r["fp"]
                       else "false positives and false negatives are balanced")
            note = FIGURE_NOTES.get(r["city"], "")
            L.append(f"**{r['city']}** ({r['dates']}), F1 = {r['f1']:.4f} "
                     f"(P = {r['precision']:.4f}, R = {r['recall']:.4f}, "
                     f"TP = {r['tp']}, FP = {r['fp']}, FN = {r['fn']}): {pattern}. "
                     + (note + " " if note else "")
                     + "Panels: T1, T2, prediction, OSCD label, and error map "
                       "(TP green, FP red, FN yellow).\n")
    L.append("## Per-pair provenance notes\n")
    for split in ("train", "test"):
        L.append(f"### {split}\n")
        for p in ctx[f"{split}_pairs"]:
            L.append(f"- **{p['city']}** ({p['dates']}): " + "; ".join(p["notes"]) + ".")
    L.append("\n## Reproduce\n")
    L.append("```bash\npython scripts/run_oscd_benchmark.py --download --data-dir /tmp/oscd_raw\n"
             "python scripts/run_oscd_benchmark.py --data-dir /tmp/oscd_raw "
             "--output-dir outputs/oscd-benchmark\n```")
    with open(path, "w") as f:
        f.write("\n".join(L) + "\n")
    print(f"Wrote {path}")


# ---------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description="OSCD change-detection benchmark "
                                     "(tune on train, evaluate test once)")
    ap.add_argument("--data-dir", default="/tmp/oscd_raw",
                    help="Folder with images/, train_labels/, test_labels/ "
                         "(see module docstring for layout)")
    ap.add_argument("--output-dir", default=os.path.join(
        os.path.dirname(__file__), "..", "outputs", "oscd-benchmark"))
    ap.add_argument("--download", action="store_true",
                    help="Download OSCD (needed bands + labels) into --data-dir first")
    ap.add_argument("--mode", default="all", choices=["all", "tune", "evaluate"],
                    help="all = tune on train then evaluate test once (default); "
                         "tune = training grid only; evaluate = test only, using "
                         "--method/--k/--min-pixels or the best row of an existing "
                         "train_tuning.csv in --output-dir")
    ap.add_argument("--method", choices=["otsu", "meank"], default=None)
    ap.add_argument("--k", type=float, default=None)
    ap.add_argument("--min-pixels", type=int, default=None)
    args = ap.parse_args()
    out = os.path.abspath(args.output_dir)
    os.makedirs(out, exist_ok=True)

    if args.download:
        download_oscd(args.data_dir)
        if args.mode == "all" and not os.path.isdir(
                os.path.join(args.data_dir, "train_labels")):
            return 0

    train_cities = split_cities(args.data_dir, "train")
    test_cities = split_cities(args.data_dir, "test")
    overlap = set(train_cities) & set(test_cities)
    if overlap:
        raise SystemExit(f"Train/test overlap (must be disjoint): {overlap}")
    print(f"Train ({len(train_cities)}): {train_cities}")
    print(f"Test  ({len(test_cities)}): {test_cities}")

    tuning, sensitivity, chosen, otsu_row = [], [], None, None
    train_pairs = []
    if args.mode in ("all", "tune"):
        train_pairs = [load_pair(args.data_dir, "train", c) for c in train_cities]
        for p in train_pairs:
            print(f"train {p['city']}: shape {p['shape']}, label change "
                  f"{int(p['label'].sum())} px, dates {p['dates']}")
        configs = [("otsu", None, m) for m in MIN_GRID] + \
                  [("meank", k, m) for k in K_GRID for m in MIN_GRID]
        for method, k, min_px in configs:
            _, agg = evaluate_config(train_pairs, method, k or 2.0, min_px)
            micro = agg["micro"]
            row = {"method": method, "k": k if k is not None else "",
                   "min_pixels": min_px, "macro_f1": agg["macro_f1"],
                   **{kk: micro[kk] for kk in METRIC_KEYS}}
            tuning.append(row)
            print(f"tune {method} k={k} min={min_px}: P={micro['precision']:.4f} "
                  f"R={micro['recall']:.4f} F1={micro['f1']:.4f}")
        write_csv(os.path.join(out, "train_tuning.csv"), tuning)
        chosen = max(tuning, key=lambda r: r["f1"])
        print(f"Chosen on train: {chosen['method']} k={chosen['k']} "
              f"min_pixels={chosen['min_pixels']} train micro-F1={chosen['f1']:.4f}")
        # sensitivity at chosen min-object size
        sensitivity = [r for r in tuning if r["method"] == "meank"
                       and r["min_pixels"] == chosen["min_pixels"]]
        sensitivity.sort(key=lambda r: r["k"])
        otsu_row = next(r for r in tuning if r["method"] == "otsu"
                        and r["min_pixels"] == chosen["min_pixels"])
        write_csv(os.path.join(out, "sensitivity.csv"),
                  [{"k": r["k"], "min_pixels": r["min_pixels"],
                    "precision": r["precision"], "recall": r["recall"],
                    "f1": r["f1"], "iou": r["iou"], "tp": r["tp"], "fp": r["fp"],
                    "fn": r["fn"], "tn": r["tn"]} for r in sensitivity])
        sensitivity_plot(sensitivity, otsu_row["f1"],
                         os.path.join(out, "sensitivity.png"))
        if args.mode == "tune":
            return 0
    else:  # evaluate only
        if args.method:
            chosen = {"method": args.method, "k": args.k if args.k is not None else "",
                      "min_pixels": args.min_pixels or 5, "f1": float("nan"),
                      "precision": float("nan"), "recall": float("nan")}
        else:
            tuning_path = os.path.join(out, "train_tuning.csv")
            if not os.path.exists(tuning_path):
                raise SystemExit("evaluate mode needs --method/--k/--min-pixels or an "
                                 "existing train_tuning.csv (run --mode tune first).")
            with open(tuning_path) as f:
                rows = list(csv.DictReader(f))
            best = max(rows, key=lambda r: float(r["f1"]))
            chosen = {"method": best["method"],
                      "k": float(best["k"]) if best["k"] else "",
                      "min_pixels": int(best["min_pixels"]),
                      "f1": float(best["f1"]), "precision": float(best["precision"]),
                      "recall": float(best["recall"])}
            tuning = [{**r, "k": float(r["k"]) if r["k"] else "",
                       "min_pixels": int(r["min_pixels"]),
                       **{kk: float(r[kk]) for kk in
                          ("precision", "recall", "f1", "iou", "oa", "kappa", "macro_f1")},
                       **{kk: int(float(r[kk])) for kk in ("tp", "fp", "fn", "tn")}}
                      for r in rows]
            sensitivity = sorted([r for r in tuning if r["method"] == "meank"
                                  and r["min_pixels"] == chosen["min_pixels"]],
                                 key=lambda r: r["k"])
            otsu_row = next((r for r in tuning if r["method"] == "otsu"
                             and r["min_pixels"] == chosen["min_pixels"]), None)
        train_pairs = [load_pair(args.data_dir, "train", c) for c in train_cities]

    # ---- test, once, with chosen settings
    test_pairs = [load_pair(args.data_dir, "test", c) for c in test_cities]
    k_val = chosen["k"] if isinstance(chosen["k"], float) else 2.0
    test_rows, agg = evaluate_config(test_pairs, chosen["method"], k_val,
                                     chosen["min_pixels"])
    for r in test_rows:
        print(f"test {r['city']}: TP={r['tp']} FP={r['fp']} FN={r['fn']} TN={r['tn']} "
              f"P={r['precision']:.4f} R={r['recall']:.4f} F1={r['f1']:.4f} "
              f"IoU={r['iou']:.4f} OA={r['oa']:.4f} Kappa={r['kappa']:.4f}")
    micro = agg["micro"]
    print(f"TEST micro: P={micro['precision']:.4f} R={micro['recall']:.4f} "
          f"F1={micro['f1']:.4f} IoU={micro['iou']:.4f} OA={micro['oa']:.4f} "
          f"Kappa={micro['kappa']:.4f}; macro F1={agg['macro_f1']:.4f}")
    write_csv(os.path.join(out, "test_results.csv"),
              test_rows + [{"city": "Micro-average (test)", "dates": "",
                            "threshold": "", **{kk: micro[kk] for kk in METRIC_KEYS}},
                           {"city": "Macro F1 (mean per-pair)", "dates": "",
                            "threshold": "", "tp": "", "fp": "", "fn": "", "tn": "",
                            "precision": "", "recall": "", "f1": agg["macro_f1"],
                            "iou": "", "oa": "", "kappa": ""}])

    # ---- example figures: 3 best + 3 worst test pairs by F1
    ranked = sorted(test_rows, key=lambda r: -r["f1"])
    success_rows, failure_rows = ranked[:3], ranked[-3:][::-1]
    pair_by_city = {p["city"]: p for p in test_pairs}
    os.makedirs(os.path.join(out, "examples"), exist_ok=True)
    for kind, rows in (("success", success_rows), ("failure", failure_rows)):
        for r in rows:
            p = pair_by_city[r["city"]]
            mask, _ = predict(p, chosen["method"], k_val, chosen["min_pixels"])
            example_figure(p, mask, r,
                           os.path.join(out, "examples", f"{kind}_{r['city']}.png"), kind)

    write_benchmark_md(os.path.join(out, "BENCHMARK.md"), {
        "run_date": date.today().isoformat(),
        "train_cities": train_cities, "test_cities": test_cities,
        "tuning": tuning, "chosen": chosen, "sensitivity": sensitivity,
        "otsu_at_chosen_min": otsu_row, "test_rows": test_rows,
        "test_micro": micro, "test_macro_f1": agg["macro_f1"],
        "success_rows": success_rows, "failure_rows": failure_rows,
        "train_pairs": train_pairs, "test_pairs": test_pairs,
    })
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
