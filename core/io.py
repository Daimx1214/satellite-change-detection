"""Raster I/O, metadata, validation helpers and exports. No Streamlit imports."""
import hashlib, io as _io, json
import numpy as np

try:
    import rasterio
    from rasterio.warp import reproject, Resampling, transform_bounds
    from rasterio.crs import CRS
except Exception:  # pragma: no cover
    rasterio = None

def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def sha256_file(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

def read_bands(path, mapping, scale=1/10000.0, offset=0.0):
    """mapping e.g. {'blue':1,'green':2,'red':3,'nir':4,'swir1':5} (1-based).
    Returns (dict of float32 arrays with nodata->NaN, rasterio profile)."""
    if rasterio is None:
        raise RuntimeError("rasterio is not installed")
    with rasterio.open(path) as src:
        out = {}
        nodata = src.nodata
        for name, idx in mapping.items():
            if idx is None:
                continue
            arr = src.read(int(idx)).astype("float32")
            if nodata is not None:
                arr[arr == np.float32(nodata)] = np.nan
            out[name] = (arr * np.float32(scale) + np.float32(offset)).astype("float32")
            # NaN must survive scaling (nan*scale+offset is nan, but be explicit)
            out[name][~np.isfinite(arr)] = np.nan
        return out, dict(src.profile)

def read_raw(path):
    """Return (array bands x H x W float32 raw DN, profile, metadata dict)."""
    if rasterio is None:
        raise RuntimeError("rasterio is not installed")
    with rasterio.open(path) as src:
        arr = src.read().astype("float32")
        meta = metadata_from_src(src)
        return arr, dict(src.profile), meta

def metadata_from_src(src):
    t = src.transform
    crs = src.crs
    return {
        "width": int(src.width), "height": int(src.height), "count": int(src.count),
        "dtype": str(src.dtypes[0]) if src.dtypes else "",
        "crs": str(crs) if crs else None,
        "crs_is_geographic": bool(crs.is_geographic) if crs else False,
        "transform": tuple(t)[:6] if t else None,
        "nodata": src.nodata,
        "pixel_size_x": abs(float(t.a)) if t else None,
        "pixel_size_y": abs(float(t.e)) if t else None,
        "bounds": tuple(src.bounds) if src.bounds else None,
        "driver": src.driver,
    }

def open_metadata(path):
    """Validate by opening; raises on non-raster files (T01)."""
    if rasterio is None:
        raise RuntimeError("rasterio is not installed")
    with rasterio.open(path) as src:
        _ = src.read(1, window=((0, min(4, src.height)), (0, min(4, src.width))))
        return metadata_from_src(src), dict(src.profile)

def pixel_area_m2(profile):
    if not profile:
        raise ValueError("Reproject to a projected CRS (e.g. UTM) before measuring area")
    t, crs = profile.get("transform"), profile.get("crs")
    if crs is None:
        raise ValueError("Reproject to a projected CRS (e.g. UTM) before measuring area")
    # crs may be a rasterio CRS or a string
    is_geo = False
    if hasattr(crs, "is_geographic"):
        is_geo = bool(crs.is_geographic)
    elif rasterio is not None:
        try:
            is_geo = bool(CRS.from_user_input(crs).is_geographic)
        except Exception:
            is_geo = str(crs).upper() in ("EPSG:4326", "CRS84")
    if is_geo:
        raise ValueError("Reproject to a projected CRS (e.g. UTM) before measuring area")
    if t is None:
        raise ValueError("No affine transform: cannot measure pixel area")
    a = t.a if hasattr(t, "a") else t[0]
    e = t.e if hasattr(t, "e") else t[4]
    return abs(float(a) * float(e))

def geographic_overlap(meta1, meta2):
    """Intersection area / smaller image area, in a common CRS if possible. None if not georeferenced."""
    b1, b2 = meta1.get("bounds"), meta2.get("bounds")
    if not b1 or not b2 or not meta1.get("crs") or not meta2.get("crs"):
        return None
    try:
        if str(meta1["crs"]) != str(meta2["crs"]) and rasterio is not None:
            b2 = transform_bounds(meta2["crs"], meta1["crs"], *b2, densify_pts=21)
    except Exception:
        return None
    ix = max(0.0, min(b1[2], b2[2]) - max(b1[0], b2[0]))
    iy = max(0.0, min(b1[3], b2[3]) - max(b1[1], b2[1]))
    inter = ix * iy
    a1 = abs(b1[2]-b1[0]) * abs(b1[3]-b1[1]); a2 = abs(b2[2]-b2[0]) * abs(b2[3]-b2[1])
    smaller = min(a1, a2)
    return float(inter / smaller) if smaller > 0 else 0.0

def write_geotiff(path, array_uint8, profile=None):
    """Write single-band uint8 GeoTIFF preserving CRS/transform from profile if given."""
    if rasterio is None:
        raise RuntimeError("rasterio is not installed")
    arr = np.asarray(array_uint8).astype("uint8")
    prof = {"driver": "GTiff", "height": arr.shape[0], "width": arr.shape[1],
            "count": 1, "dtype": "uint8", "nodata": 0, "compress": "deflate"}
    if profile:
        for k in ("crs", "transform"):
            if profile.get(k) is not None:
                prof[k] = profile[k]
    with rasterio.open(path, "w", **prof) as dst:
        dst.write(arr, 1)
    return path

def geotiff_bytes(array_uint8, profile=None):
    buf = _io.BytesIO()
    if rasterio is None:
        raise RuntimeError("rasterio is not installed")
    arr = np.asarray(array_uint8).astype("uint8")
    prof = {"driver": "GTiff", "height": arr.shape[0], "width": arr.shape[1],
            "count": 1, "dtype": "uint8", "nodata": 0, "compress": "deflate"}
    if profile:
        for k in ("crs", "transform"):
            if profile.get(k) is not None:
                prof[k] = profile[k]
    with rasterio.open(buf, "w", **prof) as dst:
        dst.write(arr, 1)
    return buf.getvalue()

def mask_to_geojson(mask, profile=None, class_map=None, max_features=5000):
    """Polygonise a boolean mask (or class map >0) to a GeoJSON FeatureCollection dict.
    Uses rasterio.features.shapes when available; falls back to pixel boxes."""
    features = []
    arr = np.asarray(class_map if class_map is not None else mask)
    binary = (arr > 0).astype("uint8")
    transform = profile.get("transform") if profile else None
    try:
        from rasterio.features import shapes as rio_shapes
        from rasterio.transform import Affine
        tr = transform if transform is not None else Affine.identity()
        src = arr.astype("int32") if class_map is not None else binary.astype("int32")
        for geom, val in rio_shapes(src, mask=binary.astype(bool), transform=tr):
            if val == 0:
                continue
            features.append({"type": "Feature", "geometry": geom,
                             "properties": {"class_id": int(val)}})
            if len(features) >= max_features:
                break
    except Exception:
        ys, xs = np.nonzero(binary)
        for y, x in list(zip(ys, xs))[:max_features]:
            features.append({"type": "Feature",
                "geometry": {"type": "Polygon", "coordinates": [[[float(x), float(y)],
                    [float(x+1), float(y)], [float(x+1), float(y+1)], [float(x), float(y+1)],
                    [float(x), float(y)]]]},
                "properties": {"class_id": int(arr[y, x]), "row": int(y), "col": int(x)}})
    fc = {"type": "FeatureCollection", "features": features}
    if profile and profile.get("crs"):
        fc["crs_note"] = f"Coordinates are in {profile['crs']}"
    return fc

def geojson_bytes(mask, profile=None, class_map=None):
    return json.dumps(mask_to_geojson(mask, profile, class_map)).encode("utf-8")
