import cv2
import numpy as np
import pytest
import core


def _textured(seed=0, size=600):
    rng = np.random.default_rng(seed)
    img = cv2.GaussianBlur((rng.random((size, size)) * 255).astype("uint8"), (0, 0), 2)
    return cv2.convertScaleAbs(img, alpha=2.0, beta=-100)


def test_affine_recovers_shift():
    img = _textured()
    M = np.array([[1, 0, 10], [0, 1, 6], [0, 0, 1]], "float64")
    mov = cv2.warpPerspective(img, M, (600, 600))
    H, inliers, rmse, size = core.register_affine(img, mov)
    assert inliers >= 30 and rmse < 1.5
    aligned = core.warp(mov, H, size)
    c = (slice(50, 550), slice(50, 550))
    assert np.abs(img[c].astype(int) - aligned[c]).mean() < 3


def test_uniform_image_fails_clearly():  # T09
    img = np.full((200, 200), 128, "uint8")
    with pytest.raises(RuntimeError):
        core.register_orb(img, img.copy())


def test_to_uint8_and_clahe():
    a = np.linspace(0, 1, 10000, dtype="float32").reshape(100, 100)
    out = core.to_uint8(a)
    assert out.dtype == np.uint8 and out.min() == 0 and out.max() == 255
    rgb = np.dstack([out, out, out])
    assert core.clahe_rgb(rgb).shape == rgb.shape


def test_warp_stack_footprint_invalid():
    stack = np.ones((2, 50, 50), "float32") * 0.5
    H = np.array([[1, 0, 10], [0, 1, 0], [0, 0, 1]], "float64")
    warped, footprint = core.warp_stack(stack, H, (50, 50))
    assert not footprint[:, :10].any() and footprint[:, 10:].all()
    assert np.isnan(warped[0, :, :10]).all()


def test_pixel_area_and_geographic_rejection():
    from rasterio.transform import Affine
    from rasterio.crs import CRS
    prof = {"transform": Affine(10, 0, 0, 0, -10, 0), "crs": CRS.from_epsg(32642)}
    assert core.pixel_area_m2(prof) == pytest.approx(100.0)
    geo = {"transform": Affine(0.001, 0, 0, 0, -0.001, 0), "crs": CRS.from_epsg(4326)}
    with pytest.raises(ValueError):
        core.pixel_area_m2(geo)
    with pytest.raises(ValueError):
        core.pixel_area_m2(None)
    with pytest.raises(ValueError):
        core.pixel_area_m2({"transform": Affine(10, 0, 0, 0, -10, 0), "crs": None})
