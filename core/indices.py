"""Spectral indices. Division by zero / NaN -> NaN (never 0)."""
import numpy as np

def _nd(a, b):
    a = np.asarray(a, dtype="float32"); b = np.asarray(b, dtype="float32")
    out = np.full(a.shape, np.nan, "float32")
    s = a + b
    np.divide(a - b, s, out=out, where=np.isfinite(s) & (np.abs(s) > 1e-6))
    return out

def ndvi(nir, red):    return _nd(nir, red)          # Tucker 1979
def ndwi(green, nir):  return _nd(green, nir)        # McFeeters 1996
def mndwi(green, sw1): return _nd(green, sw1)        # Xu 2006
def ndbi(sw1, nir):    return _nd(sw1, nir)          # Zha et al. 2003

def exg(green, red, blue):
    """Excess Green (Woebbecke et al. 1995): 2G - R - B. RGB approximate mode only."""
    return (2*np.asarray(green, "float32") - np.asarray(red, "float32")
            - np.asarray(blue, "float32")).astype("float32")

def vari(green, red, blue):
    """VARI (Gitelson et al. 2002): (G-R)/(G+R-B). RGB approximate mode only."""
    g, r, b = (np.asarray(x, "float32") for x in (green, red, blue))
    out = np.full(g.shape, np.nan, "float32")
    den = g + r - b
    np.divide(g - r, den, out=out, where=np.isfinite(den) & (np.abs(den) > 1e-6))
    return out

def bui(sw1, nir, red):
    """Built-Up Index (He et al. 2010): NDBI - NDVI."""
    return (ndbi(sw1, nir) - ndvi(nir, red)).astype("float32")

def water_mask(g, sw1, thr=0.0):
    with np.errstate(invalid="ignore"):
        return mndwi(g, sw1) > thr

def builtup_mask(sw1, nir, red, g, ndbi_thr=0.0, ndvi_cap=0.2):
    with np.errstate(invalid="ignore"):
        return (ndbi(sw1, nir) > ndbi_thr) & (ndvi(nir, red) < ndvi_cap) & (mndwi(g, sw1) < 0)

def index_means(bands):
    """Mean of each computable index over finite pixels; None if unavailable."""
    out = {}
    def mean_or_none(a):
        a = np.asarray(a); f = a[np.isfinite(a)]
        return float(f.mean()) if f.size else None
    if "nir" in bands and "red" in bands:
        out["NDVI"] = mean_or_none(ndvi(bands["nir"], bands["red"]))
    if "green" in bands and "nir" in bands:
        out["NDWI"] = mean_or_none(ndwi(bands["green"], bands["nir"]))
    if "green" in bands and "swir1" in bands:
        out["MNDWI"] = mean_or_none(mndwi(bands["green"], bands["swir1"]))
    if "swir1" in bands and "nir" in bands:
        out["NDBI"] = mean_or_none(ndbi(bands["swir1"], bands["nir"]))
    return out
