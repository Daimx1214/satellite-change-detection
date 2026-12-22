"""Registration: georeferenced reprojection (Path A) and ORB+RANSAC (Path B)."""
import numpy as np
import cv2

def reproject_to_reference(src_path, ref_path, resampling=None):
    """Reproject every band of src onto the reference grid. Bilinear by default;
    pass Resampling.nearest for masks/labels."""
    import rasterio
    from rasterio.warp import reproject, Resampling
    if resampling is None:
        resampling = Resampling.bilinear
    with rasterio.open(ref_path) as ref, rasterio.open(src_path) as src:
        dst = np.zeros((src.count, ref.height, ref.width), dtype="float32")
        for i in range(src.count):
            reproject(source=rasterio.band(src, i + 1), destination=dst[i],
                      src_transform=src.transform, src_crs=src.crs,
                      dst_transform=ref.transform, dst_crs=ref.crs,
                      resampling=resampling)
    return dst

def reproject_array_to_reference(src_arr, src_profile, ref_profile, resampling=None, dst_nodata=np.nan):
    """Array version: src_arr (bands,H,W) onto ref grid. Returns float32 stack."""
    import rasterio
    from rasterio.warp import reproject, Resampling
    if resampling is None:
        resampling = Resampling.bilinear
    src_arr = np.asarray(src_arr, dtype="float32")
    if src_arr.ndim == 2:
        src_arr = src_arr[None]
    dst = np.full((src_arr.shape[0], int(ref_profile["height"]), int(ref_profile["width"])),
                  dst_nodata, dtype="float32")
    for i in range(src_arr.shape[0]):
        reproject(source=src_arr[i], destination=dst[i],
                  src_transform=src_profile["transform"], src_crs=src_profile.get("crs"),
                  dst_transform=ref_profile["transform"], dst_crs=ref_profile.get("crs"),
                  src_nodata=np.nan, dst_nodata=dst_nodata, resampling=resampling)
    return dst

def to_uint8(a, p_low=2, p_high=98):
    a = np.asarray(a, dtype="float32")
    finite = a[np.isfinite(a)]
    if finite.size == 0:
        return np.zeros(a.shape, "uint8")
    lo, hi = np.percentile(finite, [p_low, p_high])
    return (np.clip((np.nan_to_num(a) - lo) / max(hi - lo, 1e-9), 0, 1) * 255).astype("uint8")

def _good_matches(ref8, mov8, n_features, ratio):
    orb = cv2.ORB_create(nfeatures=int(n_features))
    k1, d1 = orb.detectAndCompute(ref8, None)
    k2, d2 = orb.detectAndCompute(mov8, None)
    if d1 is None or d2 is None or len(k1) == 0 or len(k2) == 0:
        raise RuntimeError("No features found - image may be uniform / featureless. "
                           "Try the georeferenced path or a different feature count.")
    pairs = cv2.BFMatcher(cv2.NORM_HAMMING).knnMatch(d2, d1, k=2)
    good = [p[0] for p in pairs if len(p) == 2 and p[0].distance < ratio * p[1].distance]
    if len(good) < 10:
        raise RuntimeError(f"Only {len(good)} good matches - registration unreliable")
    src = np.float32([k2[m.queryIdx].pt for m in good]).reshape(-1, 1, 2)
    dst = np.float32([k1[m.trainIdx].pt for m in good]).reshape(-1, 1, 2)
    return src, dst, k1, k2, good

def register_orb(ref8, mov8, n_features=5000, ratio=0.75, ransac_thr=3.0):
    """Returns (H, inliers, rmse_px, (w,h)). H maps moving -> reference."""
    src, dst, *_ = _good_matches(ref8, mov8, n_features, ratio)
    H, inl = cv2.findHomography(src, dst, cv2.RANSAC, float(ransac_thr))
    if H is None or inl is None:
        raise RuntimeError("Homography estimation failed")
    inl = inl.ravel().astype(bool)
    if inl.sum() == 0:
        raise RuntimeError("Homography estimation failed: no inliers")
    proj = cv2.perspectiveTransform(src[inl], H)
    rmse = float(np.sqrt(np.mean(np.sum((proj - dst[inl]) ** 2, axis=2))))
    h, w = ref8.shape[:2]
    return H, int(inl.sum()), rmse, (w, h)

def register_affine(ref8, mov8, n_features=5000, ratio=0.75, ransac_thr=3.0):
    """Affine option. Returns (H3x3, inliers, rmse, (w,h)) so warp() works unchanged."""
    src, dst, *_ = _good_matches(ref8, mov8, n_features, ratio)
    M, inl = cv2.estimateAffinePartial2D(src, dst, method=cv2.RANSAC,
                                         ransacReprojThreshold=float(ransac_thr))
    if M is None or inl is None:
        raise RuntimeError("Affine estimation failed")
    inl = inl.ravel().astype(bool)
    H = np.vstack([M, [0, 0, 1]]).astype("float64")
    proj = cv2.perspectiveTransform(src[inl], H)
    rmse = float(np.sqrt(np.mean(np.sum((proj - dst[inl]) ** 2, axis=2))))
    h, w = ref8.shape[:2]
    return H, int(inl.sum()), rmse, (w, h)

def register_ecc(ref8, mov8, motion="euclidean", max_iter=200):
    """Optional ECC refinement (Evangelidis & Psarakis 2008). Returns (H, corr).
    Raises RuntimeError if it does not converge."""
    warp_mode = {"translation": cv2.MOTION_TRANSLATION, "euclidean": cv2.MOTION_EUCLIDEAN,
                 "affine": cv2.MOTION_AFFINE, "homography": cv2.MOTION_HOMOGRAPHY}[motion]
    H = np.eye(3, dtype="float32") if motion == "homography" else np.eye(2, 3, dtype="float32")
    criteria = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, int(max_iter), 1e-6)
    try:
        corr, H = cv2.findTransformECC(ref8, mov8, H, warp_mode, criteria, None, 5)
    except cv2.error as e:
        raise RuntimeError(f"ECC registration failed: {e}") from e
    if H.shape == (2, 3):
        H = np.vstack([H, [0, 0, 1]])
    return H.astype("float64"), float(corr)

def matched_points(ref8, mov8, n_features=5000, ratio=0.75, max_points=300):
    """Return (ref_pts Nx2, mov_pts Nx2) good matches for display."""
    src, dst, *_ = _good_matches(ref8, mov8, n_features, ratio)
    return dst.reshape(-1, 2)[:max_points], src.reshape(-1, 2)[:max_points]

def warp(img, H, size, interp=cv2.INTER_LINEAR, border_value=0):
    return cv2.warpPerspective(img, H, size, flags=interp,
                               borderMode=cv2.BORDER_CONSTANT, borderValue=border_value)

def warp_stack(stack, H, size, interp=cv2.INTER_LINEAR):
    """Warp (bands,H,W) float32; outside footprint -> NaN."""
    out = np.empty((stack.shape[0], size[1], size[0]), dtype="float32")
    for i in range(stack.shape[0]):
        out[i] = warp(np.nan_to_num(stack[i], nan=0.0), H, size, interp, border_value=0)
    footprint = warp(np.ones(stack.shape[1:], "uint8") * 255, H, size,
                     cv2.INTER_NEAREST, border_value=0) > 0
    out[:, ~footprint] = np.nan
    return out, footprint

def grids_aligned(profile1, profile2):
    """True if same shape, CRS and transform (already-aligned assertion, Path A)."""
    if not profile1 or not profile2:
        return False
    if (profile1.get("width"), profile1.get("height")) != (profile2.get("width"), profile2.get("height")):
        return False
    if str(profile1.get("crs")) != str(profile2.get("crs")):
        return False
    t1, t2 = profile1.get("transform"), profile2.get("transform")
    if t1 is None or t2 is None:
        return False
    return all(abs(float(a) - float(b)) < 1e-9 for a, b in zip(tuple(t1)[:6], tuple(t2)[:6]))

def common_crop(a, b, valid):
    """Crop two stacks + valid mask to the bounding box of valid pixels.
    Returns (a, b, valid, (r0,r1,c0,c1))."""
    ys, xs = np.nonzero(valid)
    if ys.size == 0:
        return a, b, valid, (0, a.shape[1], 0, a.shape[2])
    r0, r1, c0, c1 = int(ys.min()), int(ys.max())+1, int(xs.min()), int(xs.max())+1
    return a[:, r0:r1, c0:c1], b[:, r0:r1, c0:c1], valid[r0:r1, c0:c1], (r0, r1, c0, c1)


def register_with_stats(ref8, mov8, n_features=5000, ratio=0.75,
                        ransac_thr=3.0, model="homography"):
    """Like register_orb/register_affine but also reports the good-match count.
    Returns dict(H, matches, inliers, rmse_px, size, ref_pts, mov_pts)."""
    src, dst, *_ = _good_matches(ref8, mov8, n_features, ratio)
    if model == "affine":
        M, inl = cv2.estimateAffinePartial2D(src, dst, method=cv2.RANSAC,
                                             ransacReprojThreshold=float(ransac_thr))
        if M is None or inl is None:
            raise RuntimeError("Affine estimation failed")
        H = np.vstack([M, [0, 0, 1]]).astype("float64")
    else:
        H, inl = cv2.findHomography(src, dst, cv2.RANSAC, float(ransac_thr))
        if H is None or inl is None:
            raise RuntimeError("Homography estimation failed")
    inl = inl.ravel().astype(bool)
    if inl.sum() == 0:
        raise RuntimeError("Registration failed: no inliers")
    proj = cv2.perspectiveTransform(src[inl], H)
    rmse = float(np.sqrt(np.mean(np.sum((proj - dst[inl]) ** 2, axis=2))))
    h, w = ref8.shape[:2]
    return {"H": H, "matches": int(len(src)), "inliers": int(inl.sum()),
            "rmse_px": rmse, "size": (w, h),
            "ref_pts": dst.reshape(-1, 2)[:300], "mov_pts": src.reshape(-1, 2)[:300]}
