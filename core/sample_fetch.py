"""Fetch bundled sample scenes from their public source when the GeoTIFFs
are not present locally (e.g. the GitHub / Streamlit Cloud deployment,
where the 67 MB of sample rasters are not committed).

The exact public Cloud-Optimized GeoTIFF URLs and AOI bounding box are
recorded in each area's ``metadata.json`` (``source_urls`` / ``bbox``),
so the same Sentinel-2 L2A scenes are cropped again from the public
``sentinel-cogs`` bucket.  Only the AOI window is read (range reads).
DN handling matches ``scripts/download_sample_data.py``: Earth Search
COGs already have the BOA offset subtracted, so +1000 is added back to
non-zero DN when the recorded offset is -1000, keeping the ESA DN
convention the pipeline expects.

Attribution: Contains modified Copernicus Sentinel data (per-area years
are recorded in each metadata.json).
"""
import json
import os
import shutil
import tempfile
from pathlib import Path

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.warp import transform as warp_transform
from rasterio.windows import Window, from_bounds

BAND_ORDER = ("blue", "green", "red", "nir", "swir1")


def _window_for(src, bbox_lonlat, center_lonlat=None, size_px=None):
    """Exact AOI window: centre + size from metadata (same maths as
    scripts/download_sample_data.py), bbox only as fallback."""
    if center_lonlat and size_px:
        xs, ys = warp_transform("EPSG:4326", src.crs,
                                [center_lonlat[0]], [center_lonlat[1]])
        size = int(size_px)
        col0 = int(round((xs[0] - src.transform.c) / src.transform.a)) - size // 2
        row0 = int(round((ys[0] - src.transform.f) / src.transform.e)) - size // 2
        col0 -= col0 % 2
        row0 -= row0 % 2
        return col0, row0, size
    xs, ys = warp_transform("EPSG:4326", src.crs,
                            [bbox_lonlat[0], bbox_lonlat[2]],
                            [bbox_lonlat[1], bbox_lonlat[3]])
    win = from_bounds(min(xs), min(ys), max(xs), max(ys), transform=src.transform)
    col0, row0 = int(round(win.col_off)), int(round(win.row_off))
    size = int(round(max(win.width, win.height)))
    col0 -= col0 % 2
    row0 -= row0 % 2
    size += size % 2
    return col0, row0, size


def _gdal_env():
    """GDAL options for /vsicurl reads (mirrors the download script)."""
    import os
    opts = {"GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR",
            "CPL_VSIL_CURL_ALLOWED_EXTENSIONS": ".tif",
            "GDAL_HTTP_MULTIRANGE": "YES",
            "GDAL_HTTP_MERGE_CONSECUTIVE_RANGES": "YES",
            "VSI_CACHE": "TRUE", "GDAL_HTTP_TIMEOUT": "120",
            "GDAL_HTTP_MAX_RETRY": "3", "GDAL_HTTP_RETRY_DELAY": "2"}
    for cand in (os.environ.get("SSL_CERT_FILE"),
                 "/etc/ssl/certs/ca-certificates.crt"):
        if cand and Path(cand).exists():
            opts["GDAL_CURL_CA_BUNDLE"] = cand
            break
    return rasterio.Env(**opts)


def _read(url, col0, row0, size, out_size=None, resampling=Resampling.nearest):
    with rasterio.open(url) as src:
        kwargs = {"window": Window(col0, row0, size, size), "resampling": resampling}
        if out_size:
            kwargs["out_shape"] = (out_size, out_size)
        return src.read(1, **kwargs), src.crs, src.transform


def fetch_scene(urls, bbox, out_stack, out_scl, boa_offset, center=None, size_px=None):
    """Crop one date (5-band stack + SCL) from public COGs to local files."""
    with rasterio.open(urls["blue"]) as src:
        crs, transform = src.crs, src.transform
        col0, row0, size = _window_for(src, bbox, center, size_px)
    aoi_transform = rasterio.Affine(transform.a, 0, transform.c + col0 * transform.a,
                                    0, transform.e, transform.f + row0 * transform.e)
    shift = 1000 if boa_offset == -1000 else 0
    stack = np.zeros((len(BAND_ORDER), size, size), dtype=np.uint16)
    for i, band in enumerate(BAND_ORDER):
        if band == "swir1":  # 20 m -> bilinear onto the 10 m grid
            arr, _, _ = _read(urls[band], col0 // 2, row0 // 2, size // 2,
                              out_size=size, resampling=Resampling.bilinear)
        else:
            arr, _, _ = _read(urls[band], col0, row0, size)
        if arr.shape != (size, size):  # 20 m band edge rounding
            from PIL import Image
            mode = "F" if band == "swir1" else "I"
            arr = np.asarray(Image.fromarray(arr.astype("float32")).resize(
                (size, size), Image.BILINEAR if band == "swir1" else Image.NEAREST))
        arr = arr.astype(np.uint16)
        if shift:
            nz = arr > 0
            arr[nz] = (arr[nz].astype(np.uint32) + shift).astype(np.uint16)
        stack[i] = arr
    scl, _, _ = _read(urls["scl"], col0 // 2, row0 // 2, size // 2,
                      out_size=size, resampling=Resampling.nearest)
    if scl.shape != (size, size):
        from PIL import Image
        scl = np.asarray(Image.fromarray(scl.astype("float32")).resize(
            (size, size), Image.NEAREST))
    profile = {"driver": "GTiff", "height": size, "width": size,
               "count": len(BAND_ORDER), "dtype": "uint16", "crs": crs,
               "transform": aoi_transform, "nodata": 0, "compress": "deflate",
               "predictor": 2, "tiled": True, "blockxsize": 256, "blockysize": 256}
    out_stack.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(out_stack, "w", **profile) as dst:
        dst.write(stack)
        for i, band in enumerate(BAND_ORDER, start=1):
            dst.set_band_description(i, band)
    with rasterio.open(out_scl, "w", **dict(profile, count=1, dtype="uint8",
                                            predictor=1)) as dst:
        dst.write(scl.astype(np.uint8), 1)
        dst.set_band_description(1, "SCL")
    return out_stack


def ensure_sample_files(area_dir):
    """Download any missing t1/t2 (+SCL) GeoTIFFs for a sample area.

    Returns list of fetched file names (empty when everything was local).
    """
    area_dir = Path(area_dir)
    meta = json.loads((area_dir / "metadata.json").read_text(encoding="utf-8"))
    fetched = []
    for label in ("t1", "t2"):
        sub = meta[label]
        stack_path = area_dir / sub["file"]
        scl_path = area_dir / sub["scl_file"]
        if stack_path.is_file() and scl_path.is_file():
            continue
        urls = meta["source_urls"][label]
        with _gdal_env():
            fetch_scene(urls, meta["bbox"], stack_path, scl_path,
                        sub.get("boa_add_offset", 0),
                        center=meta.get("aoi_center_lonlat"),
                        size_px=meta.get("aoi_size_px"))
        fetched.append(sub["file"])
    return fetched


def _is_writable(folder):
    folder = Path(folder)
    try:
        folder.mkdir(parents=True, exist_ok=True)
        probe = folder / ".scd_write_test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return True
    except OSError:
        return False


def sample_cache_dir(area_id):
    """Writable fallback cache (Streamlit Cloud app dir may be read-only)."""
    root = os.environ.get("SCD_SAMPLE_CACHE_DIR") or str(
        Path(tempfile.gettempdir()) / "scd-sample-cache")
    return Path(root) / area_id


def materialise_sample_area(area_dir):
    """Return a folder containing t1/t2 (+SCL) GeoTIFFs for an area.

    Bundled copy: returns ``area_dir`` unchanged. Deployed copy (no
    GeoTIFFs in the repo): downloads the scenes into ``area_dir`` when
    writable, otherwise into a temp cache dir, and returns that folder.
    """
    area_dir = Path(area_dir)
    meta = json.loads((area_dir / "metadata.json").read_text(encoding="utf-8"))
    wanted = []
    for label in ("t1", "t2"):
        wanted.append(meta[label]["file"])
        if meta[label].get("scl_file"):
            wanted.append(meta[label]["scl_file"])
    if all((area_dir / name).is_file() for name in wanted):
        return area_dir
    dest = area_dir if _is_writable(area_dir) else sample_cache_dir(
        meta.get("area_id") or area_dir.name)
    dest.mkdir(parents=True, exist_ok=True)
    if dest != area_dir and not (dest / "metadata.json").is_file():
        shutil.copyfile(area_dir / "metadata.json", dest / "metadata.json")
    for label in ("t1", "t2"):
        sub = meta[label]
        stack_path = dest / sub["file"]
        scl_path = dest / sub["scl_file"]
        if stack_path.is_file() and scl_path.is_file():
            continue
        urls = meta["source_urls"][label]
        with _gdal_env():
            fetch_scene(urls, meta["bbox"], stack_path, scl_path,
                        sub.get("boa_add_offset", 0),
                        center=meta.get("aoi_center_lonlat"),
                        size_px=meta.get("aoi_size_px"))
    return dest
