#!/usr/bin/env python3
"""Download real Sentinel-2 L2A sample pairs for the change-detection app.

Source: Earth Search STAC (https://earth-search.aws.element84.com/v1/search),
collection ``sentinel-2-l2a``; band assets are public Cloud-Optimized GeoTIFFs
on the ``sentinel-cogs`` S3 bucket.  Only the AOI window of each band is read
(GDAL /vsicurl range reads), never the full 10980x10980 tile.

For every study area the script
  1. searches STAC by bbox + datetime + cloud cover and records the candidates
     considered in ``data/sample/<area_id>/search_candidates.json``;
  2. selects the pinned product IDs below (chosen from those candidates for
     same tile, same platform, same season, lowest practical cloud cover --
     pinning keeps the sample data reproducible);
  3. crops a square-ish AOI around the change hotspot: B02/B03/B04/B08 (10 m),
     B11 SWIR1 (20 m, bilinear to the 10 m grid) and SCL (20 m, nearest);
  4. stacks blue,green,red,nir,swir1 as a deflate-compressed uint16 GeoTIFF
     (CRS + transform preserved) plus a separate uint8 SCL GeoTIFF;
  5. writes ``metadata.json`` (exact schema used by the app / run script).

BOA_ADD_OFFSET handling (verified, not guessed)
------------------------------------------------
All selected scenes have processing baseline >= 04.00, so in the ESA product
reflectance = (DN - 1000) / 10000, i.e. BOA_ADD_OFFSET = -1000.  However the
Earth Search COGs have *already* had that offset subtracted from the stored
DN values: the STAC item property ``earthsearch:boa_offset_applied`` is true,
``raster:bands`` lists scale 0.0001 / offset -0.1, and empirically sea pixels
in the Dubai tile have red DN ~214 (reflectance 0.021 with offset 0, negative
with -1000).  The granule_metadata.xml asset contains no BOA_ADD_OFFSET entry
(that field lives in the product-level MTD_MSIL2A.xml, which is not publicly
fetchable from the sentinel-s2-l2a bucket).  To keep the stored stacks in the
original ESA DN convention taught by the blueprint, this script adds 1000
back to every non-zero DN when ``earthsearch:boa_offset_applied`` is true and
baseline >= 04.00, and records ``boa_add_offset = -1000`` in metadata.json.
Nodata DN 0 is left as 0.  If a future scene has the flag false, DN is stored
as downloaded and the recorded offset follows the baseline rule alone.

Usage:  .venv/bin/python scripts/download_sample_data.py [--area AREA_ID]
Attribution: Contains modified Copernicus Sentinel data (per-area years are
recorded in each metadata.json).
"""
import argparse
import hashlib
import json
import os
import sys
import time
import urllib.request
from pathlib import Path

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.warp import transform as warp_transform
from rasterio.warp import transform_bounds
from rasterio.windows import Window

STAC_URL = "https://earth-search.aws.element84.com/v1/search"
COLLECTION = "sentinel-2-l2a"
PROJECT_ROOT = Path(__file__).resolve().parent.parent
SAMPLE_DIR = PROJECT_ROOT / "data" / "sample"
DOWNLOAD_DATE = "2026-12-21"

# band name in stack order -> STAC asset key
BAND_ASSETS = [("blue", "blue"), ("green", "green"), ("red", "red"),
               ("nir", "nir"), ("swir1", "swir16")]
BAND_MAPPING = {"blue": 1, "green": 2, "red": 3, "nir": 4, "swir1": 5}

AREAS = [
    {
        "area_id": "dubai_urban",
        "title": "Dubai (Jebel Ali / Dubai South / Palm Jebel Ali) - urban expansion",
        "expected_change": "Urban expansion and coastal construction (Palm Jebel Ali "
                           "reclamation restarted, Dubai South growth) 2019 -> 2024",
        "tile": "40RBN",
        "search_bbox": [54.9, 24.9, 55.13, 25.25],
        "search_windows": {"t1": "2019-09-01T00:00:00Z/2019-09-30T23:59:59Z",
                           "t2": "2024-09-01T00:00:00Z/2024-09-30T23:59:59Z"},
        "cloud_lt": 10,
        "product_ids": {"t1": "S2B_40RBN_20190926_1_L2A",
                        "t2": "S2B_40RBN_20240929_0_L2A"},
        "aoi_center_lonlat": [55.06, 24.97],
        "aoi_size_px": 1100,
        "aoi_note": "11x11 km AOI centred 55.06E 24.97N covering Palm Jebel Ali trunk, "
                    "Jebel Ali and the western edge of Dubai South (the part of "
                    "Dubai inside MGRS tile 40RBN, which ends at ~55.13E). "
                    "Same platform (Sentinel-2B), same tile, both late September.",
    },
    {
        "area_id": "lake_mead_water",
        "title": "Lake Mead (Boulder Basin) - water level fall",
        "expected_change": "Water loss / shoreline retreat as Lake Mead fell from "
                           "Sep 2019 levels to near its historic low in Sep 2022",
        "tile": "11SPA",
        "search_bbox": [-114.9, 36.03, -114.65, 36.2],
        "search_windows": {"t1": "2019-09-01T00:00:00Z/2019-09-30T23:59:59Z",
                           "t2": "2022-09-01T00:00:00Z/2022-09-30T23:59:59Z"},
        "cloud_lt": 10,
        "product_ids": {"t1": "S2A_11SPA_20190908_1_L2A",
                        "t2": "S2A_11SPA_20220922_0_L2A"},
        "aoi_center_lonlat": [-114.78, 36.09],
        "aoi_size_px": 1100,
        "aoi_note": "11x11 km AOI centred 114.78W 36.09N over Las Vegas Bay / western Boulder Basin, "
                    "Lake Mead (tile 11SPA holds the main Boulder Basin water body; "
                    "an earlier 11SQV AOI proved to be mostly south-shore desert). "
                    "Same platform (Sentinel-2A), same tile 11SPA, "
                    "both September; 2022 follows the July 2022 historic low "
                    "water level, so shoreline retreat / water loss is expected.",
    },
    {
        "area_id": "rondonia_vegetation",
        "title": "Rondonia (BR-364 frontier, Porto Velho) - deforestation",
        "expected_change": "Vegetation loss (deforestation along BR-364 side roads) "
                           "2019 -> 2024",
        "tile": "20LMR",
        "search_bbox": [-63.9, -9.1, -63.0, -8.2],
        "search_windows": {"t1": "2019-08-01T00:00:00Z/2019-09-30T23:59:59Z",
                           "t2": "2024-08-01T00:00:00Z/2024-09-30T23:59:59Z"},
        "cloud_lt": 15,
        "product_ids": {"t1": "S2B_20LMR_20190829_1_L2A",
                        "t2": "S2B_20LMR_20240822_0_L2A"},
        "aoi_center_lonlat": [-63.45, -8.95],
        "aoi_size_px": 1100,
        "aoi_note": "11x11 km AOI centred 63.45W 8.95S on the BR-364 "
                    "deforestation frontier between Candeias do Jamari and "
                    "Itapua do Oeste, Rondonia. The clearer 2019-09-01 scene was rejected: "
                    "its datastrip covers only a western sliver of the tile (80% nodata). "
                    "Chosen over Punjab/Multan "
                    "because dry-season (Aug/Sep) pairs are near cloud-free "
                    "and forest loss is unambiguous, whereas Multan crop "
                    "phenology confounds vegetation change. Same platform "
                    "(Sentinel-2B), same tile 20LMR, dry season both dates.",
    },
    {
        "area_id": "sindh_flood",
        "title": "Sindh (Dadu / Manchar Lake) - 2022 flood",
        "expected_change": "Water gain: Sep 2022 flood inundation around Dadu and "
                           "Manchar Lake versus Sep 2021",
        "tile": "42RUQ",
        "search_bbox": [67.4, 26.4, 68.0, 27.0],
        "search_windows": {"t1": "2021-08-01T00:00:00Z/2021-09-30T23:59:59Z",
                           "t2": "2022-08-01T00:00:00Z/2022-09-30T23:59:59Z"},
        "cloud_lt": 60,
        "product_ids": {"t1": "S2A_42RUQ_20210918_1_L2A",
                        "t2": "S2A_42RUQ_20220910_0_L2A"},
        "aoi_center_lonlat": [67.74, 26.68],
        "aoi_size_px": 1200,
        "aoi_note": "12x12 km AOI centred 67.74E 26.68N covering Dadu town, "
                    "the Indus floodplain west bank and the northern shore of "
                    "Manchar Lake. Bonus area: a usable low-cloud pair exists "
                    "(both September, Sentinel-2A, tile 42RUQ, <0.1% scene "
                    "cloud), with 2022-09-10 shortly after the peak 2022 "
                    "Sindh flood inundation.",
    },
]


def gdal_env():
    """GDAL options for fast, reliable /vsicurl windowed reads."""
    opts = {
        "GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR",
        "CPL_VSIL_CURL_ALLOWED_EXTENSIONS": ".tif",
        "GDAL_HTTP_MULTIRANGE": "YES",
        "GDAL_HTTP_MERGE_CONSECUTIVE_RANGES": "YES",
        "VSI_CACHE": "TRUE",
        "GDAL_HTTP_TIMEOUT": "120",
        "GDAL_HTTP_CONNECTTIMEOUT": "30",
        "GDAL_HTTP_MAX_RETRY": "3",
        "GDAL_HTTP_RETRY_DELAY": "2",
    }
    # Some sandboxes route HTTPS through a TLS-intercepting proxy whose CA is
    # in the system bundle / SSL_CERT_FILE but not in GDAL's bundled CA file.
    for cand in (os.environ.get("SSL_CERT_FILE"),
                 "/etc/ssl/certs/ca-certificates.crt"):
        if cand and Path(cand).exists():
            opts["GDAL_CURL_CA_BUNDLE"] = cand
            break
    return rasterio.Env(**opts)


def stac_search(bbox=None, datetime=None, cloud_lt=None, ids=None, limit=100):
    body = {"collections": [COLLECTION], "limit": limit}
    if bbox:
        body["bbox"] = bbox
    if datetime:
        body["datetime"] = datetime
    if cloud_lt is not None:
        body["query"] = {"eo:cloud_cover": {"lt": cloud_lt}}
    if ids:
        body["ids"] = ids
    req = urllib.request.Request(
        STAC_URL, data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=90) as resp:
        feats = json.load(resp)["features"]
    feats.sort(key=lambda f: f["properties"].get("eo:cloud_cover", 999.0))
    return feats


def candidate_record(feat):
    p = feat["properties"]
    return {"id": feat["id"], "date": p.get("datetime", "")[:10],
            "cloud_percent": p.get("eo:cloud_cover"),
            "platform": p.get("platform"),
            "processing_baseline": p.get("s2:processing_baseline"),
            "grid_code": p.get("grid:code"),
            "nodata_percent": p.get("s2:nodata_pixel_percentage")}


def read_window(url, col0, row0, size, resampling=None, retries=3):
    """Windowed read of a square AOI from a COG; returns (array, profile info).

    ``col0/row0/size`` are in the band's native pixels.  When ``resampling``
    is given the window is read at ``out_shape=(2*size, 2*size)`` (20 m -> 10 m).
    """
    last = None
    for attempt in range(retries):
        try:
            with rasterio.open(url) as src:
                win = Window(col0, row0, size, size)
                if resampling is not None:
                    arr = src.read(1, window=win, out_shape=(2 * size, 2 * size),
                                   resampling=resampling)
                else:
                    arr = src.read(1, window=win)
                return arr, src.crs, src.transform
        except Exception as exc:  # transient network / range-read failures
            last = exc
            print(f"    retry {attempt + 1}/{retries} for {url.rsplit('/', 1)[-1]}: {exc}")
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"Failed to read {url}") from last


def boa_offset_for(item):
    """Return (boa_add_offset_to_record, dn_shift_to_restore).

    Baseline >= 04.00 products carry BOA_ADD_OFFSET = -1000.  Earth Search
    COGs already have it subtracted (earthsearch:boa_offset_applied), so the
    DN shift restores the original ESA DN convention (+1000 on non-zero DN).
    """
    p = item["properties"]
    baseline = str(p.get("s2:processing_baseline", "0"))
    try:
        baseline_f = float(baseline)
    except ValueError:
        baseline_f = 0.0
    offset = -1000 if baseline_f >= 4.0 else 0
    applied = bool(p.get("earthsearch:boa_offset_applied"))
    shift = -offset if (applied and offset != 0) else 0
    return offset, shift, baseline, applied


def download_scene(item, area, out_dir, label):
    """Crop + stack one date. Returns (meta_dict, source_urls, crs_str, bbox)."""
    size = int(area["aoi_size_px"])
    assert size % 2 == 0, "AOI size must be even for exact 20m->10m alignment"
    assets = item["assets"]
    # Reference grid from the 10 m blue band.
    with rasterio.open(assets["blue"]["href"]) as src:
        crs, transform = src.crs, src.transform
        width, height = src.width, src.height
    lon, lat = area["aoi_center_lonlat"]
    xs, ys = warp_transform("EPSG:4326", crs, [lon], [lat])
    cx, cy = xs[0], ys[0]
    # Snap window origin to an even pixel so 20 m pixels cover exact 2x2 blocks.
    col0 = int(round((cx - transform.c) / transform.a)) - size // 2
    row0 = int(round((cy - transform.f) / transform.e)) - size // 2
    col0 -= col0 % 2
    row0 -= row0 % 2
    if not (0 <= col0 and col0 + size <= width and 0 <= row0 and row0 + size <= height):
        raise ValueError(f"AOI window {(col0, row0, size)} outside tile {(width, height)}")
    aoi_transform = rasterio.Affine(transform.a, 0, transform.c + col0 * transform.a,
                                    0, transform.e, transform.f + row0 * transform.e)
    offset, shift, baseline, applied = boa_offset_for(item)
    print(f"  {label} {item['id']} baseline={baseline} "
          f"boa_offset_applied={applied} -> recorded offset {offset}, DN shift +{shift}")

    stack = np.zeros((len(BAND_ASSETS), size, size), dtype=np.uint16)
    source_urls = {}
    for i, (band_name, asset_key) in enumerate(BAND_ASSETS):
        url = assets[asset_key]["href"]
        source_urls[band_name] = url
        if band_name == "swir1":  # B11, 20 m -> bilinear to 10 m grid
            arr, band_crs, _ = read_window(url, col0 // 2, row0 // 2, size // 2,
                                           resampling=Resampling.bilinear)
        else:
            arr, band_crs, _ = read_window(url, col0, row0, size)
        if str(band_crs) != str(crs):
            raise ValueError(f"{band_name} CRS {band_crs} != reference {crs}")
        arr = arr.astype(np.uint16)
        if shift:
            nz = arr > 0
            arr[nz] = (arr[nz].astype(np.uint32) + shift).astype(np.uint16)
        stack[i] = arr
        nodata_frac = float((arr == 0).mean())
        print(f"    {band_name}: DN min={arr.min()} median={int(np.median(arr))} "
              f"max={arr.max()} nodata={nodata_frac:.1%}")
        if nodata_frac > 0.20:
            raise ValueError(
                f"{item['id']} {band_name}: {nodata_frac:.0%} nodata in AOI - "
                "scene datastrip probably does not cover the AOI; pick another scene")

    scl_url = assets["scl"]["href"]
    source_urls["scl"] = scl_url
    scl, _, _ = read_window(scl_url, col0 // 2, row0 // 2, size // 2,
                            resampling=Resampling.nearest)
    scl = scl.astype(np.uint8)
    if "granule_metadata" in assets:
        source_urls["granule_metadata"] = assets["granule_metadata"]["href"]

    profile = {"driver": "GTiff", "height": size, "width": size,
               "count": len(BAND_ASSETS), "dtype": "uint16", "crs": crs,
               "transform": aoi_transform, "nodata": 0, "compress": "deflate",
               "predictor": 2, "tiled": True, "blockxsize": 256, "blockysize": 256}
    stack_path = out_dir / f"{label}.tif"
    with rasterio.open(stack_path, "w", **profile) as dst:
        dst.write(stack)
        for i, (band_name, _) in enumerate(BAND_ASSETS, start=1):
            dst.set_band_description(i, band_name)
    scl_profile = dict(profile, count=1, dtype="uint8", predictor=1)
    scl_path = out_dir / f"{label}_scl.tif"
    with rasterio.open(scl_path, "w", **scl_profile) as dst:
        dst.write(scl, 1)
        dst.set_band_description(1, "SCL")

    sha = hashlib.sha256(stack_path.read_bytes()).hexdigest()
    p = item["properties"]
    meta = {"date": p.get("datetime", "")[:10], "product_id": item["id"],
            "tile": area["tile"], "cloud_percent": p.get("eo:cloud_cover"),
            "boa_add_offset": offset, "file": f"{label}.tif",
            "scl_file": f"{label}_scl.tif", "sha256": sha}
    left, bottom, right, top = rasterio.transform.array_bounds(size, size, aoi_transform)
    bbox = list(transform_bounds(crs, "EPSG:4326", left, bottom, right, top))
    epsg = crs.to_epsg()
    return meta, source_urls, (f"EPSG:{epsg}" if epsg else str(crs)), bbox


def download_area(area):
    area_id = area["area_id"]
    out_dir = SAMPLE_DIR / area_id
    out_dir.mkdir(parents=True, exist_ok=True)
    print(f"\n== {area_id}: {area['title']}")

    candidates = {}
    for label in ("t1", "t2"):
        feats = stac_search(bbox=area["search_bbox"],
                            datetime=area["search_windows"][label],
                            cloud_lt=area["cloud_lt"])
        candidates[label] = [candidate_record(f) for f in feats]
        print(f"  {label} search {area['search_windows'][label]} "
              f"cloud<{area['cloud_lt']}%: {len(feats)} candidates; clearest: "
              + ", ".join(f"{c['id']} ({c['cloud_percent']:.3f}%)"
                          for c in candidates[label][:3]))
    (out_dir / "search_candidates.json").write_text(json.dumps(
        {"area_id": area_id, "search_bbox": area["search_bbox"],
         "search_windows": area["search_windows"], "cloud_lt": area["cloud_lt"],
         "selected": area["product_ids"], "candidates": candidates}, indent=2))

    items = {f["id"]: f for f in stac_search(ids=list(area["product_ids"].values()),
                                             cloud_lt=None)}
    missing = set(area["product_ids"].values()) - set(items)
    if missing:
        raise RuntimeError(f"STAC did not return pinned products: {missing}")

    metas, urls, crs_str, bbox = {}, {}, None, None
    with gdal_env():
        for label in ("t1", "t2"):
            meta, source_urls, crs_str, bbox = download_scene(
                items[area["product_ids"][label]], area, out_dir, label)
            metas[label] = meta
            urls[label] = source_urls
    years = sorted({metas["t1"]["date"][:4], metas["t2"]["date"][:4]})
    metadata = {
        "area_id": area_id,
        "title": area["title"],
        "expected_change": area["expected_change"],
        "sensor": "Sentinel-2 L2A",
        "t1": metas["t1"],
        "t2": metas["t2"],
        "bbox": [round(v, 6) for v in bbox],
        "crs": crs_str,
        "band_mapping": BAND_MAPPING,
        "attribution": "Contains modified Copernicus Sentinel data " + ", ".join(years),
        "download_date": DOWNLOAD_DATE,
        "source_urls": {"stac_api": STAC_URL, "collection": COLLECTION, **urls},
        "aoi_note": area["aoi_note"] + " DN stored in ESA convention "
                    "(Earth Search COG offset restored, see script docstring); "
                    "reflectance = (DN + boa_add_offset) / 10000.",
    }
    (out_dir / "metadata.json").write_text(json.dumps(metadata, indent=2))
    total = sum(f.stat().st_size for f in out_dir.iterdir())
    print(f"  wrote {out_dir} ({total / 1e6:.2f} MB), bbox={metadata['bbox']}, crs={crs_str}")
    return metadata


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--area", help="only download this area_id")
    args = parser.parse_args()
    areas = [a for a in AREAS if not args.area or a["area_id"] == args.area]
    if not areas:
        sys.exit(f"unknown area {args.area!r}; choose from {[a['area_id'] for a in AREAS]}")
    for area in areas:
        download_area(area)
    print("\nDone. Sample data in", SAMPLE_DIR)


if __name__ == "__main__":
    main()
