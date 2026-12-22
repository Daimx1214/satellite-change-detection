import numpy as np
import pytest
import core


def test_all_indices_hand_values():
    g = np.array([[0.10]], "f4"); r = np.array([[0.10]], "f4")
    nir = np.array([[0.50]], "f4"); sw = np.array([[0.20]], "f4")
    assert core.ndvi(nir, r)[0, 0] == pytest.approx(0.4 / 0.6, rel=1e-6)
    assert core.ndwi(g, nir)[0, 0] == pytest.approx(-0.4 / 0.6, rel=1e-6)
    assert core.mndwi(g, sw)[0, 0] == pytest.approx(-0.1 / 0.3, rel=1e-6)
    assert core.ndbi(sw, nir)[0, 0] == pytest.approx(-0.3 / 0.7, rel=1e-6)
    assert core.bui(sw, nir, r)[0, 0] == pytest.approx(-0.3/0.7 - 0.4/0.6, rel=1e-5)


def test_nan_propagates_never_zero():
    a = np.array([[np.nan, 0.0]], "f4"); b = np.array([[0.2, 0.0]], "f4")
    out = core.ndvi(a, b)
    assert np.isnan(out[0, 0]) and np.isnan(out[0, 1])


def test_exg_vari():
    g = np.array([[0.3]], "f4"); r = np.array([[0.1]], "f4"); b = np.array([[0.1]], "f4")
    assert core.exg(g, r, b)[0, 0] == pytest.approx(0.4, abs=1e-6)
    assert core.vari(g, r, b)[0, 0] == pytest.approx(0.2 / 0.3, rel=1e-6)


def test_reflectance_conversions():  # T06, T07
    assert core.sentinel2_reflectance(np.array([5000.0], "f4"), boa_offset=-1000)[0] == \
        pytest.approx(0.4)                       # (5000-1000)/10000
    assert core.sentinel2_reflectance(np.array([5000.0], "f4"), boa_offset=0)[0] == \
        pytest.approx(0.5)
    assert core.landsat_reflectance(np.array([20000.0], "f4"))[0] == pytest.approx(0.35)
    assert np.isnan(core.landsat_reflectance(np.array([0.0], "f4"))[0])  # fill
    assert core.generic_reflectance(np.array([255.0], "f4"))[0] == pytest.approx(1.0)


def test_water_and_builtup_masks():
    # water: green .08, swir .01 -> MNDWI > 0
    assert core.water_mask(np.array([[.08]], "f4"), np.array([[.01]], "f4"))[0, 0]
    # built-up-like: swir .30 nir .20 red .15 green .10
    m = core.builtup_mask(np.array([[.30]], "f4"), np.array([[.20]], "f4"),
                          np.array([[.15]], "f4"), np.array([[.10]], "f4"))
    assert m[0, 0]
