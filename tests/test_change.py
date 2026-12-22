import numpy as np
import pytest
import core


def test_threshold_methods():
    mag = np.zeros((10, 10), "float32"); mag[:5] = 1.0
    valid = np.ones((10, 10), bool)
    mask, t = core.threshold_change(mag, valid, method="manual", manual=0.5)
    assert mask.sum() == 50 and t == 0.5
    mask2, t2 = core.threshold_change(mag, valid, method="meank", k=0.0)
    assert t2 == pytest.approx(0.5)
    with pytest.raises(ValueError):
        core.threshold_change(mag, np.zeros((10, 10), bool))  # no valid pixels (T16 path)


def test_clean_mask_removes_speckle():
    mask = np.zeros((40, 40), bool); mask[10:25, 10:25] = True; mask[0, 0] = True
    cleaned = core.clean_mask(mask, min_pixels=5, ksize=3)
    assert not cleaned[0, 0] and cleaned[15, 15]
    assert core.clean_mask(np.zeros((10, 10), bool)).sum() == 0


def test_difference_and_ratio():
    a = np.full((10, 10), 0.2, "float32"); b = a.copy(); b[:5] = 0.4
    mag, valid = core.difference_magnitude(a, b)
    assert mag.max() == pytest.approx(0.2, abs=1e-6) and valid.all()
    rmag, rvalid = core.ratio_magnitude(a, b)
    assert rmag[0, 0] == pytest.approx(np.log(2), rel=1e-5)
    zmag, zvalid = core.ratio_magnitude(np.zeros((2, 2), "f4"), b[:2, :2])
    assert not zvalid.any()


def test_other_change_class6_and_invalid():
    cls = np.zeros((10, 10), "uint8"); cls[:2] = 1
    binary = np.zeros((10, 10), bool); binary[:5] = True
    valid = np.ones((10, 10), bool); valid[4] = False
    out = core.add_other_change(cls, binary, valid)
    assert (out[2:4] == 6).all() and (out[:2] == 1).all() and (out[4] == 0).all()


def test_urban_class_fires_and_priority():
    sh = (8, 8)
    def px(g, r, nir, sw):
        return dict(green=np.full(sh, g, "f4"), red=np.full(sh, r, "f4"),
                    nir=np.full(sh, nir, "f4"), swir1=np.full(sh, sw, "f4"))
    veg = px(.08, .05, .40, .15)
    urban = px(.10, .15, .20, .30)   # NDBI>0, NDVI<0.2, MNDWI<0
    v = np.ones(sh, bool)
    assert np.unique(core.classify_changes(veg, urban, v)).tolist() == [3]
    invalid = np.zeros(sh, bool)
    assert np.unique(core.classify_changes(veg, urban, invalid)).tolist() == [0]


def test_component_and_grid_stats():
    mask = np.zeros((40, 40), bool); mask[0:10, 0:10] = True; mask[30:35, 30:35] = True
    n, largest = core.component_stats(mask)
    assert n == 2 and largest == 100
    grid = core.grid_change_percent(mask, np.ones((40, 40), bool), 4, 4)
    assert grid[0, 0] == pytest.approx(100.0) and grid[1, 1] == 0.0
