"""Reflectance conversion, valid masks, denoise, radiometric normalisation."""
import numpy as np
import cv2

SCL_BAD = [0, 1, 3, 8, 9, 10, 11]
SCL_NAMES = {0: "No data", 1: "Saturated/defective", 2: "Dark area", 3: "Cloud shadow",
             4: "Vegetation", 5: "Bare soil", 6: "Water", 7: "Unclassified",
             8: "Cloud medium probability", 9: "Cloud high probability",
             10: "Thin cirrus", 11: "Snow/ice"}

def sentinel2_reflectance(dn, boa_offset=0):
    """(DN + BOA_ADD_OFFSET) / 10000. BOA offset is 0 or -1000 (processing baseline >= 04.00)."""
    return ((np.asarray(dn, dtype="float32") + np.float32(boa_offset)) / np.float32(10000.0)).astype("float32")

def landsat_reflectance(dn):
    """DN * 0.0000275 - 0.2 ; fill DN=0 -> NaN."""
    dn = np.asarray(dn, dtype="float32")
    out = (dn * np.float32(0.0000275) - np.float32(0.2)).astype("float32")
    out[dn == 0] = np.nan
    return out

def generic_reflectance(dn):
    """value / 255. Not physical reflectance; only relative comparison is meaningful."""
    return (np.asarray(dn, dtype="float32") / np.float32(255.0)).astype("float32")

def to_reflectance(dn, sensor, boa_offset=0):
    s = str(sensor).lower()
    if "sentinel" in s:
        return sentinel2_reflectance(dn, boa_offset)
    if "landsat" in s:
        return landsat_reflectance(dn)
    return generic_reflectance(dn)

def sentinel2_valid_mask(scl, mask_snow=True):
    """True = usable pixel. SCL classes removed: 0,1,3,8,9,10 (and 11 snow/ice by default)."""
    bad_codes = [0, 1, 3, 8, 9, 10] + ([11] if mask_snow else [])
    return ~np.isin(np.asarray(scl), bad_codes)

def landsat_valid_mask(qa_pixel):
    """Landsat Collection 2 QA_PIXEL bits: 0 fill, 1 dilated cloud, 2 cirrus,
    3 cloud, 4 cloud shadow, 5 snow."""
    qa = np.asarray(qa_pixel)
    bad = np.zeros(qa.shape, bool)
    for bit in (0, 1, 2, 3, 4, 5):
        bad |= ((qa >> bit) & 1).astype(bool)
    return ~bad

def mask_breakdown_scl(scl, mask_snow=True):
    scl = np.asarray(scl); total = scl.size or 1
    groups = {"nodata": [0, 1], "cloud": [8, 9, 10], "shadow": [3], "snow": [11]}
    out = {}
    for k, codes in groups.items():
        out[k] = 100.0 * float(np.isin(scl, codes).sum()) / total
    out["valid"] = 100.0 * float(sentinel2_valid_mask(scl, mask_snow=mask_snow).sum()) / total
    return out

def mask_breakdown_qa(qa):
    qa = np.asarray(qa); total = qa.size or 1
    def bitpct(bits):
        m = np.zeros(qa.shape, bool)
        for b in bits:
            m |= ((qa >> b) & 1).astype(bool)
        return 100.0 * float(m.sum()) / total
    return {"nodata": bitpct([0]), "cloud": bitpct([1, 2, 3]),
            "shadow": bitpct([4]), "snow": bitpct([5]),
            "valid": 100.0 * float(landsat_valid_mask(qa).sum()) / total}

def denoise_median(band, ksize=3):
    band = np.asarray(band, dtype="float32")
    finite = np.isfinite(band)
    fill = float(np.median(band[finite])) if finite.any() else 0.0
    b = np.where(finite, band, fill).astype("float32")
    if ksize in (3, 5):
        out = cv2.medianBlur(b, ksize)
    else:
        out = cv2.GaussianBlur(b, (ksize, ksize), 0)
    out = np.asarray(out, dtype="float32")
    out[~finite] = np.nan
    return out

def denoise_gaussian(band, sigma=1.0):
    band = np.asarray(band, dtype="float32")
    finite = np.isfinite(band)
    fill = float(np.median(band[finite])) if finite.any() else 0.0
    b = np.where(finite, band, fill).astype("float32")
    out = cv2.GaussianBlur(b, (0, 0), float(sigma)).astype("float32")
    out[~finite] = np.nan
    return out

def denoise_stack(stack, method="median", ksize=3, sigma=1.0):
    """stack: (bands,H,W). method: none|median|gaussian."""
    stack = np.asarray(stack, dtype="float32")
    if method in (None, "none"):
        return stack.copy()
    out = np.empty_like(stack)
    for i in range(stack.shape[0]):
        out[i] = denoise_median(stack[i], ksize) if method == "median" else denoise_gaussian(stack[i], sigma)
    return out

def normalize_radiometry(moving, reference):
    """Match the histogram of `moving` (T2) to `reference` (T1), band by band,
    using finite pixels only (quantile mapping). NaN pixels stay NaN; masked
    cloud/shadow values never enter either histogram."""
    moving = np.asarray(moving, dtype="float32"); reference = np.asarray(reference, dtype="float32")
    out = np.empty_like(moving)
    quantiles = np.linspace(0, 1, 257)
    for i in range(moving.shape[0]):
        m, r = moving[i], reference[i]
        mf, rf = m[np.isfinite(m)], r[np.isfinite(r)]
        if mf.size < 10 or rf.size < 10:
            out[i] = m; continue
        src_q = np.quantile(mf, quantiles)
        ref_q = np.quantile(rf, quantiles)
        # np.interp needs increasing xp; collapse duplicate quantiles
        keep = np.concatenate(([True], np.diff(src_q) > 0))
        matched = np.interp(np.nan_to_num(m), src_q[keep], ref_q[keep]).astype("float32")
        matched[~np.isfinite(m)] = np.nan
        out[i] = matched
    return out

def apply_valid_mask(stack, valid):
    out = np.asarray(stack, dtype="float32").copy()
    out[:, ~np.asarray(valid, bool)] = np.nan
    return out
