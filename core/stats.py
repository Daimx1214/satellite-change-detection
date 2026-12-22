"""Area statistics. Percent is None ('not defined') when there are no valid pixels."""
import numpy as np
from .classify import CLASS_NAMES

def change_stats(mask, valid, pix_area_m2):
    mask = np.asarray(mask, bool); valid = np.asarray(valid, bool)
    changed, total = int((mask & valid).sum()), int(valid.sum())
    percent = round(100.0 * changed / total, 3) if total else None
    ha = changed * float(pix_area_m2) / 10_000.0
    return {"changed_pixels": changed, "valid_pixels": total,
            "percent_change": percent,
            "changed_area_ha": round(ha, 3),
            "changed_area_km2": round(ha / 100.0, 6),
            "valid_area_ha": round(total * float(pix_area_m2) / 10_000.0, 3)}

def class_area_table(cls, valid, pix_area_m2, include_other=True):
    cls = np.asarray(cls); valid = np.asarray(valid, bool)
    total = int(valid.sum())
    ids = [1, 2, 3, 4, 5] + ([6] if include_other else [])
    rows = []
    for k in ids:
        c = int(((cls == k) & valid).sum())
        ha = c * float(pix_area_m2) / 1e4
        rows.append((CLASS_NAMES[k], c, round(ha, 2),
                     round(100.0 * c / total, 3) if total else None))
    return rows

def area_from_pixels(count, pix_area_m2):
    ha = count * float(pix_area_m2) / 1e4
    return {"pixels": int(count), "ha": ha, "km2": ha / 100.0}

def gain_loss_stats(mask_t1, mask_t2, valid, pix_area_m2):
    """Area at T1/T2, gain, loss, net for a thematic mask (veg/urban/water)."""
    valid = np.asarray(valid, bool)
    m1 = np.asarray(mask_t1, bool) & valid; m2 = np.asarray(mask_t2, bool) & valid
    gain = int((~m1 & m2 & valid).sum()); loss = int((m1 & ~m2).sum())
    total = int(valid.sum())
    def pct(c):
        return round(100.0 * c / total, 3) if total else None
    pa = float(pix_area_m2)
    return {"area_t1_pixels": int(m1.sum()), "area_t2_pixels": int(m2.sum()),
            "gain_pixels": gain, "loss_pixels": loss, "net_pixels": gain - loss,
            "area_t1_ha": m1.sum()*pa/1e4, "area_t2_ha": m2.sum()*pa/1e4,
            "gain_ha": gain*pa/1e4, "loss_ha": loss*pa/1e4,
            "net_ha": (gain-loss)*pa/1e4,
            "gain_percent": pct(gain), "loss_percent": pct(loss),
            "net_percent": pct(gain-loss) if total else None,
            "valid_pixels": total}

def magnitude_stats(mag, valid, threshold=None):
    v = np.asarray(mag, "float32")[np.asarray(valid, bool)]
    v = v[np.isfinite(v)]
    if v.size == 0:
        return {"mean": None, "std": None, "min": None, "max": None, "threshold": threshold}
    return {"mean": float(v.mean()), "std": float(v.std()),
            "min": float(v.min()), "max": float(v.max()), "threshold": threshold}

def format_percent(p, digits=2):
    return "not defined" if p is None else f"{p:.{digits}f}%"
