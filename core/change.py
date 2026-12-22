"""Change magnitude, thresholding and mask cleaning."""
import numpy as np
import cv2

def change_magnitude(t1, t2):
    """t1, t2: (bands,H,W) float32. Euclidean length of the change vector (CVA).
    Returns (magnitude float32, valid bool)."""
    t1 = np.asarray(t1, "float32"); t2 = np.asarray(t2, "float32")
    d = t2 - t1
    valid = np.all(np.isfinite(d), axis=0)
    mag = np.sqrt(np.sum(np.where(np.isfinite(d), d, 0) ** 2, axis=0)).astype("float32")
    return mag, valid

def difference_magnitude(t1, t2):
    """Single-band/index differencing: |T2-T1| for (H,W) or first band of stacks."""
    a = np.asarray(t1, "float32"); b = np.asarray(t2, "float32")
    if a.ndim == 3:
        a, b = a[0], b[0]
    d = b - a
    valid = np.isfinite(d)
    return np.abs(np.nan_to_num(d)).astype("float32"), valid

def ratio_magnitude(t1, t2):
    """Ratioing: |log(T2/T1)| for a single band/index; invalid where either <= 0 or NaN."""
    a = np.asarray(t1, "float32"); b = np.asarray(t2, "float32")
    if a.ndim == 3:
        a, b = a[0], b[0]
    valid = np.isfinite(a) & np.isfinite(b) & (a > 1e-6) & (b > 1e-6)
    mag = np.zeros(a.shape, "float32")
    mag[valid] = np.abs(np.log(b[valid] / a[valid]))
    return mag, valid

def threshold_change(mag, valid, method="otsu", k=2.0, manual=None):
    """Returns (mask, threshold). method: otsu | meank | manual.
    Raises ValueError with a clear message when there are no valid pixels."""
    mag = np.asarray(mag, "float32"); valid = np.asarray(valid, bool)
    v = mag[valid & np.isfinite(mag)]
    if v.size == 0:
        raise ValueError("No valid pixels: every pixel is masked. Choose another date/scene.")
    method = str(method).lower()
    if method == "manual":
        if manual is None:
            raise ValueError("manual threshold value is required for method='manual'")
        t = float(manual)
    elif method in ("meank", "mean+k", "mean_k_sigma"):
        t = float(v.mean() + float(k) * v.std())
    elif method == "otsu":
        if float(v.max()) == float(v.min()):
            t = float(v.max())  # identical images -> nothing exceeds threshold
        else:
            from skimage.filters import threshold_otsu
            t = float(threshold_otsu(v))
    else:
        raise ValueError(f"Unknown threshold method: {method}")
    return (mag > t) & valid, t

def clean_mask(mask, min_pixels=5, ksize=3):
    """Morphological opening then closing (ksize x ksize), then remove
    8-connected components smaller than min_pixels."""
    mask = np.asarray(mask, bool)
    if not mask.any():
        return mask.copy()
    kern = np.ones((int(ksize), int(ksize)), np.uint8)
    m = cv2.morphologyEx(mask.astype("uint8"), cv2.MORPH_OPEN, kern)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, kern)
    n, lab, stats, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
    if n <= 1:
        return np.zeros_like(mask)
    keep = np.zeros(n, bool)
    keep[1:] = stats[1:, cv2.CC_STAT_AREA] >= int(min_pixels)
    return keep[lab]

def component_stats(mask):
    """(count, largest_region_pixels) with 8-connectivity."""
    mask = np.asarray(mask, bool)
    if not mask.any():
        return 0, 0
    n, lab, stats, _ = cv2.connectedComponentsWithStats(mask.astype("uint8"), connectivity=8)
    areas = stats[1:, cv2.CC_STAT_AREA]
    return int(n - 1), int(areas.max()) if areas.size else 0

def grid_change_percent(mask, valid, rows=4, cols=4):
    """rows x cols array of % changed within valid pixels; NaN where no valid pixels."""
    mask = np.asarray(mask, bool); valid = np.asarray(valid, bool)
    h, w = mask.shape
    out = np.full((rows, cols), np.nan)
    for i in range(rows):
        for j in range(cols):
            r0, r1 = i*h//rows, (i+1)*h//rows
            c0, c1 = j*w//cols, (j+1)*w//cols
            v = valid[r0:r1, c0:c1]
            if v.sum():
                out[i, j] = 100.0 * float((mask[r0:r1, c0:c1] & v).sum()) / float(v.sum())
    return out
