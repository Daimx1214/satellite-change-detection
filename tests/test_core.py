"""Blueprint Ch.11.2 unit tests T05, T08, T10-T15 (exact expected values).
Run: python -m pytest -q tests"""
import cv2
import numpy as np
import pytest

import core


def test_ndvi_known_values():  # T12
    nir = np.array([[0.5, 0.2]], "float32"); red = np.array([[0.1, 0.2]], "float32")
    out = core.ndvi(nir, red)
    assert out[0, 0] == pytest.approx(0.4 / 0.6, rel=1e-6)   # (0.5-0.1)/(0.5+0.1)
    assert out[0, 1] == pytest.approx(0.0, abs=1e-7)


def test_index_division_by_zero_is_nan():  # T13
    z = np.zeros((1, 1), "float32")
    assert np.isnan(core.ndvi(z, z)[0, 0])


def test_identical_images_have_no_change():  # T10
    a = np.random.default_rng(1).random((5, 40, 40)).astype("float32")
    mag, valid = core.change_magnitude(a, a.copy())
    assert mag.max() == 0
    mask, _ = core.threshold_change(mag + 1e-9 * 0, valid, method="meank", k=2.0)
    assert mask.sum() == 0


def test_known_block_is_detected():  # T11
    a = np.full((5, 60, 60), 0.2, "float32"); b = a.copy()
    b[:, 10:30, 10:30] += 0.3
    mag, valid = core.change_magnitude(a, b)
    mask, _ = core.threshold_change(mag, valid, "otsu")
    truth = np.zeros((60, 60), bool); truth[10:30, 10:30] = True
    assert core.evaluate(mask, truth, valid)["f1"] == pytest.approx(1.0)


def test_stats_by_hand():  # T15
    mask = np.zeros((10, 10), bool); mask[:2, :5] = True             # 10 changed pixels
    valid = np.ones((10, 10), bool)
    s = core.change_stats(mask, valid, 100.0)                        # 10 m pixels
    assert s["changed_pixels"] == 10 and s["percent_change"] == 10.0
    assert s["changed_area_ha"] == pytest.approx(0.1)                # 10 x 100 m2 = 1000 m2 = 0.1 ha


def test_registration_recovers_shift():  # T08
    rng = np.random.default_rng(0)
    img = cv2.GaussianBlur((rng.random((600, 600)) * 255).astype("uint8"), (0, 0), 2)
    img = cv2.convertScaleAbs(img, alpha=2.0, beta=-100)
    M = np.array([[1, 0, 12], [0, 1, -8], [0, 0, 1]], "float64")    # known shift (12, -8)
    mov = cv2.warpPerspective(img, M, (600, 600))
    H, inliers, rmse, size = core.register_orb(img, mov)
    assert inliers >= 30 and rmse < 1.5
    aligned = core.warp(mov, H, size)
    c = (slice(50, 550), slice(50, 550))
    assert np.abs(img[c].astype(int) - aligned[c]).mean() < 3


def test_valid_masks():  # T05
    assert core.sentinel2_valid_mask(np.array([4, 9, 6, 0, 3, 10])).tolist() == \
        [True, False, True, False, False, False]
    qa = np.array([0b1000000, 0b1001000], dtype="uint16")           # clear / cloud (bit 3)
    assert core.landsat_valid_mask(qa).tolist() == [True, False]


def test_classes():  # T14
    sh = (8, 8)
    def px(g, r, nir, sw):
        return dict(green=np.full(sh, g, "f4"), red=np.full(sh, r, "f4"),
                    nir=np.full(sh, nir, "f4"), swir1=np.full(sh, sw, "f4"))
    veg, soil, water = px(.08, .05, .40, .15), px(.10, .15, .20, .12), px(.08, .05, .02, .01)
    v = np.ones(sh, bool)
    assert np.unique(core.classify_changes(veg, soil, v)).tolist() == [2]
    assert np.unique(core.classify_changes(soil, veg, v)).tolist() == [1]
    assert np.unique(core.classify_changes(veg, water, v)).tolist() == [4]
    assert np.unique(core.classify_changes(water, veg, v)).tolist() == [5]
