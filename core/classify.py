"""Change classification (Ch.6.5). Later rules override earlier:
vegetation < urban < water. Invalid pixels are always class 0."""
import numpy as np
from .indices import ndvi, water_mask, builtup_mask

CLASS_NAMES = {0: "No change / invalid", 1: "Vegetation gain", 2: "Vegetation loss",
               3: "Urban expansion", 4: "Water gain", 5: "Water loss", 6: "Other change"}
# Okabe-Ito colour-blind-safe class colours (Ch.7.3)
CLASS_COLORS = {1: "#009E73", 2: "#D55E00", 3: "#CC79A7",
                4: "#56B4E9", 5: "#E69F00", 6: "#F0E442"}

def classify_changes(b1, b2, valid, d_ndvi=0.2, veg_thr=0.3,
                     ndbi_thr=0.0, ndvi_cap=0.2, water_thr=0.0):
    """b1/b2: dicts with green, red, nir, swir1. Returns uint8 class map 0-5."""
    n1, n2 = ndvi(b1["nir"], b1["red"]), ndvi(b2["nir"], b2["red"])
    dn = n2 - n1
    w1 = water_mask(b1["green"], b1["swir1"], water_thr)
    w2 = water_mask(b2["green"], b2["swir1"], water_thr)
    u1 = builtup_mask(b1["swir1"], b1["nir"], b1["red"], b1["green"], ndbi_thr, ndvi_cap)
    u2 = builtup_mask(b2["swir1"], b2["nir"], b2["red"], b2["green"], ndbi_thr, ndvi_cap)
    cls = np.zeros(n1.shape, "uint8")
    with np.errstate(invalid="ignore"):
        cls[(dn > d_ndvi) & (n2 > veg_thr)] = 1
        cls[(dn < -d_ndvi) & (n1 > veg_thr)] = 2
    cls[~u1 & u2] = 3          # urban overrides vegetation
    cls[~w1 & w2] = 4          # water overrides everything
    cls[w1 & ~w2] = 5
    cls[~np.asarray(valid, bool)] = 0
    return cls

def add_other_change(cls, binary_mask, valid):
    """App-layer class 6: changed by binary mask but matched no spectral rule."""
    out = np.asarray(cls, "uint8").copy()
    other = np.asarray(binary_mask, bool) & (out == 0) & np.asarray(valid, bool)
    out[other] = 6
    out[~np.asarray(valid, bool)] = 0
    return out

def hex_to_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))

def class_map_rgb(cls, visible=None):
    """HxWx3 uint8 rendering; class 0 transparent-black. visible: set of class ids to show."""
    cls = np.asarray(cls)
    out = np.zeros(cls.shape + (3,), "uint8")
    for cid, hexcol in CLASS_COLORS.items():
        if visible is not None and cid not in visible:
            continue
        out[cls == cid] = hex_to_rgb(hexcol)
    return out

def overlay_classes(base_rgb8, cls, opacity=0.7, visible=None):
    base = np.asarray(base_rgb8, "float32")
    colours = class_map_rgb(cls, visible).astype("float32")
    mask = (np.asarray(cls) > 0)
    if visible is not None:
        mask &= np.isin(cls, list(visible))
    out = base.copy()
    out[mask] = (1 - opacity) * base[mask] + opacity * colours[mask]
    return np.clip(out, 0, 255).astype("uint8")

def outline_mask(mask):
    import cv2
    m = np.asarray(mask, bool).astype("uint8")
    eroded = cv2.erode(m, np.ones((3, 3), np.uint8))
    return (m - eroded).astype(bool)
