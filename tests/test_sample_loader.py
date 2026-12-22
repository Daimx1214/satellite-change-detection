"""Sample study-area loader + full-pipeline tests.

SYNTHETIC data only (labelled synthetic, built in tmp_path): verifies the
discovery contract, metadata parsing, session-state shape and the headless
pipeline mechanics. Real sample areas under data/sample/ are produced by a
separate data workflow and are never written by these tests.
"""
import datetime
import hashlib
import json
import os

import numpy as np
import pytest

import core
import ui_common as ui

ROOT = os.path.join(os.path.dirname(__file__), "..")
NAMES = ["blue", "green", "red", "nir", "swir1"]
VEG = [400, 800, 500, 4000, 1500]       # DN (reflectance x10000)
WATER = [600, 800, 500, 200, 100]


def _write_tif(path, stack, crs="EPSG:32642"):
    import rasterio
    from rasterio.transform import Affine
    stack = np.asarray(stack)
    with rasterio.open(path, "w", driver="GTiff", height=stack.shape[1],
                       width=stack.shape[2], count=stack.shape[0],
                       dtype=str(stack.dtype), crs=crs,
                       transform=Affine(10, 0, 500000, 0, -10, 4000000)) as dst:
        dst.write(stack)


def _synthetic_area(root, area_id="synthetic_lake", boa=-1000):
    """Create a labelled-synthetic sample area; returns its directory."""
    area_dir = root / area_id
    area_dir.mkdir(parents=True)
    rng = np.random.default_rng(7)
    base = np.zeros((5, 80, 80), "uint16")
    for i, v in enumerate(VEG):
        base[i] = np.clip(v + rng.normal(0, 60, (80, 80)), 0, 10000)
    t1 = base.copy()
    t2 = base.copy()
    for i, v in enumerate(WATER):       # synthetic water-gain block
        t2[i, 20:50, 20:50] = v
    scl = np.full((1, 80, 80), 4, "uint8")          # vegetation = valid
    scl[0, :5, :] = 9                                # cloud strip = masked
    meta = {"area_id": area_id, "title": "Synthetic Lake (test fixture)",
            "expected_change": "Water gain (synthetic)",
            "sensor": "Sentinel-2 L2A",
            "bbox": [500000, 3999200, 500800, 4000000], "crs": "EPSG:32642",
            "band_mapping": {n: i + 1 for i, n in enumerate(NAMES)},
            "attribution": "Synthetic test fixture - not real satellite data.",
            "download_date": "2026-12-21"}
    for key, stack, date in (("t1", t1, "2021-09-01"), ("t2", t2, "2023-09-01")):
        # DN stored with BOA offset applied, as in baseline >= 04.00 products
        _write_tif(area_dir / f"{key}.tif",
                   np.clip(stack.astype(int) - boa, 0, 65535).astype("uint16"))
        _write_tif(area_dir / f"{key}_scl.tif", scl)
        meta[key] = {"date": date, "product_id": f"SYNTHETIC_{key.upper()}",
                     "tile": "T42SYN", "cloud_percent": 1.5,
                     "boa_add_offset": boa, "file": f"{key}.tif",
                     "scl_file": f"{key}_scl.tif",
                     "sha256": hashlib.sha256(
                         (area_dir / f"{key}.tif").read_bytes()).hexdigest()}
    (area_dir / "metadata.json").write_text(json.dumps(meta))
    return area_dir


def test_discovery_finds_areas_and_reports_problems(tmp_path):
    _synthetic_area(tmp_path)
    broken = tmp_path / "broken_area"
    broken.mkdir()
    (broken / "metadata.json").write_text('{"area_id": "broken", "t1": {}, "t2": {}}')
    areas, problems = ui.discover_sample_areas(tmp_path)
    assert [a["area_id"] for a in areas] == ["synthetic_lake"]
    assert len(problems) == 1 and "broken_area" in problems[0]
    area = areas[0]
    assert area["t1"]["date"] == datetime.date(2021, 9, 1)
    assert area["t2"]["boa_add_offset"] == -1000
    assert area["mapping"] == {n: i + 1 for i, n in enumerate(NAMES)}
    assert area["t1"]["scl_path"].endswith("t1_scl.tif")


def test_discovery_missing_root_is_graceful(tmp_path):
    areas, problems = ui.discover_sample_areas(tmp_path / "does_not_exist")
    assert areas == [] and problems == []


def test_parse_rejects_bad_metadata(tmp_path):
    with pytest.raises(ValueError):
        ui.parse_sample_metadata({"t1": {"date": "2023-01-01", "file": "x.tif"},
                                  "t2": {"date": "2021-01-01", "file": "y.tif"}},
                                 tmp_path)
    with pytest.raises(ValueError):
        ui.parse_sample_metadata({"sensor": "Nope", "t1": {}, "t2": {}}, tmp_path)


def test_build_inputs_matches_upload_contract(tmp_path):
    _synthetic_area(tmp_path)
    area = ui.discover_sample_areas(tmp_path)[0][0]
    inputs = ui.build_sample_inputs(area)
    for key in ("t1", "t2"):
        entry = inputs[key]
        for field in ("path", "name", "sha256", "date", "sensor", "meta",
                      "profile", "mask_path", "boa_offset", "product_id",
                      "tile", "cloud_percent"):
            assert field in entry, (key, field)
        assert entry["meta"]["count"] == 5
        assert entry["sha256"] == core.sha256_file(entry["path"])
    assert inputs["mapping"] == area["mapping"]
    assert inputs["boa_offset"] == -1000
    assert inputs["overlap"] == pytest.approx(1.0)
    assert inputs["sample"]["area_id"] == "synthetic_lake"


def test_apply_and_full_pipeline_end_to_end(tmp_path):
    _synthetic_area(tmp_path)
    area = ui.discover_sample_areas(tmp_path)[0][0]
    state = {}
    ui.apply_sample_area(area, state=state)
    assert state["sensor"] == "Sentinel-2 L2A"
    assert state["done"] == {"Upload": True}
    assert state["meta"]["study_area"].startswith("Synthetic Lake")
    summary = ui.run_full_pipeline(state)
    for step in ("Upload", "Preprocess", "Register", "Enhance",
                 "Detect Change", "Analysis", "Statistics"):
        assert state["done"][step], step
    for key in ("preprocess", "aligned", "registration", "enhance",
                "detection", "analysis", "statistics"):
        assert state[key], key
    # cloud strip (5 of 80 rows) masked on both dates
    assert summary["masked_percent"] == pytest.approx(6.25, abs=0.6)
    # synthetic 30x30 water block must be found as change + water gain
    assert summary["changed_pixels"] > 600
    assert summary["percent_change"] > 5
    water_row = [r for r in summary["class_rows"] if r[0] == "Water gain"][0]
    assert water_row[1] > 600
    assert state["analysis"]["water"]["stats"]["gain_ha"] > 5
    assert state["analysis"]["vegetation"]["mode"] == "NDVI"
    assert state["registration"]["metrics"]["rmse_px"] == 0.0


def test_thumbnail_is_true_colour_rgb(tmp_path):
    _synthetic_area(tmp_path)
    area = ui.discover_sample_areas(tmp_path)[0][0]
    thumb = ui.sample_thumbnail(area, "t2")
    assert thumb is not None and thumb.shape == (80, 80, 3)
    assert thumb.dtype == np.uint8


def test_home_and_upload_render_sample_cards(tmp_path, monkeypatch):
    _synthetic_area(tmp_path)
    monkeypatch.setattr(ui, "SAMPLE_ROOT", tmp_path)
    from streamlit.testing.v1 import AppTest
    for page in ("app.py", "pages/1_Upload.py"):
        at = AppTest.from_file(os.path.join(ROOT, page), default_timeout=90)
        at.run()
        assert not at.exception, f"{page}: {[e.value for e in at.exception]}"
        labels = [b.label for b in at.button]
        assert any("Load only" in label for label in labels), (page, labels)
        assert any("View this area's result" in label for label in labels), (page, labels)


def test_home_load_and_run_pipeline_button(tmp_path, monkeypatch):
    _synthetic_area(tmp_path)
    monkeypatch.setattr(ui, "SAMPLE_ROOT", tmp_path)
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(os.path.join(ROOT, "app.py"), default_timeout=120)
    at.run()
    buttons = [b for b in at.button if "View this area's result" in b.label]
    assert buttons
    buttons[0].click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.session_state["inputs"]["sample"]["area_id"] == "synthetic_lake"
    assert at.session_state["detection"]["stats"]["changed_pixels"] > 600
    assert at.session_state["pipeline_summary"]["percent_change"] > 5


# ---- core audit fixes -------------------------------------------------

def test_normalize_radiometry_ignores_nan():
    rng = np.random.default_rng(3)
    ref = rng.normal(0.3, 0.05, (1, 60, 60)).astype("float32")
    mov = (ref * 1.4 + 0.05).astype("float32")
    mov[:, :10] = np.nan                      # masked cloud strip
    out = core.normalize_radiometry(mov, ref)
    assert np.isnan(out[:, :10]).all()
    finite = np.isfinite(out)
    assert abs(float(out[finite].mean()) - float(ref[finite].mean())) < 0.02


def test_denoise_does_not_bleed_zero_into_neighbours():
    band = np.full((21, 21), 0.4, "float32")
    band[10, 10] = np.nan
    out = core.denoise_median(band, 3)
    assert np.isnan(out[10, 10])
    assert out[10, 11] == pytest.approx(0.4, abs=0.05)


def test_mask_breakdown_respects_snow_toggle():
    scl = np.array([[4, 11], [9, 4]])
    assert core.mask_breakdown_scl(scl, mask_snow=True)["valid"] == 50.0
    assert core.mask_breakdown_scl(scl, mask_snow=False)["valid"] == 75.0


def test_swir_composite_band_order():
    rows = np.linspace(0, 1, 16, dtype="float32")[:, None] * np.ones((1, 16), "float32")
    cols = rows.T.copy()
    bands = {"swir1": cols, "nir": np.full((16, 16), 0.5, "float32"),
             "red": rows, "green": cols, "blue": np.zeros((16, 16), "float32")}
    rgb = core.composite(bands, "swir")   # B11, B8, B4 -> R=swir1, G=nir, B=red
    assert rgb[0, -1, 0] > rgb[0, 0, 0]       # R channel follows columns (SWIR1)
    assert rgb[-1, 0, 2] > rgb[0, 0, 2]       # B channel follows rows (red B4)
    assert rgb[..., 1].max() == 0             # constant NIR stretches to 0


def test_sample_fetch_noop_when_bundled_and_metadata_has_aoi():
    """Deployed copy fetches sample scenes from public COGs; locally the
    bundled files must make it a no-op, and metadata must carry the exact
    AOI centre/size so fetched crops are identical to bundled ones."""
    from core.sample_fetch import ensure_sample_files
    areas, problems = ui.discover_sample_areas()
    assert not problems and len(areas) == 4
    for area in areas:
        assert ensure_sample_files(area["dir"]) == []
        meta = area["metadata"]
        assert meta["aoi_center_lonlat"] and meta["aoi_size_px"] in (1100, 1200)
        assert meta["source_urls"]["t1"]["blue"].startswith("https://")


# ---- deployed copy: metadata only, GeoTIFFs downloaded on first use ----

def _metadata_only_area(root, area_id="synthetic_lake"):
    """Synthetic area with metadata.json but NO GeoTIFFs (deployed state)."""
    area_dir = _synthetic_area(root, area_id=area_id)
    meta = json.loads((area_dir / "metadata.json").read_text())
    meta["source_urls"] = {k: {b: f"https://example.invalid/{k}_{b}.tif"
                               for b in NAMES + ["scl"]}
                           for k in ("t1", "t2")}
    meta["aoi_center_lonlat"] = [0.0, 0.0]
    meta["aoi_size_px"] = 80
    (area_dir / "metadata.json").write_text(json.dumps(meta))
    for tif in area_dir.glob("*.tif"):
        tif.unlink()
    return area_dir


def test_discovery_lists_metadata_only_areas(tmp_path):
    _metadata_only_area(tmp_path)
    areas, problems = ui.discover_sample_areas(tmp_path)
    assert problems == []
    assert [a["area_id"] for a in areas] == ["synthetic_lake"]
    assert areas[0]["needs_download"] is True
    assert areas[0]["t1"]["local"] is False


def test_home_renders_cards_without_local_geotiffs(tmp_path, monkeypatch):
    _metadata_only_area(tmp_path)
    monkeypatch.setattr(ui, "SAMPLE_ROOT", tmp_path)
    monkeypatch.setattr(ui, "_thumbnail_for", lambda area, which="t2": None)
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(os.path.join(ROOT, "app.py"), default_timeout=90)
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    labels = [b.label for b in at.button]
    assert any("View this area's result" in label for label in labels), labels
    texts = " ".join(str(getattr(el, "value", "")) for el in at.markdown)
    assert "No sample areas were found" not in texts
    assert "It downloads when you press" in texts  # clean placeholder, no broken image


def test_build_inputs_fetches_missing_scenes(tmp_path, monkeypatch):
    import core.sample_fetch as sf
    # keep a pristine synthetic copy to serve as the "downloaded" scenes
    src_dir = _synthetic_area(tmp_path / "src")
    area_dir = _metadata_only_area(tmp_path / "deployed")
    calls = []

    def fake_fetch(urls, bbox, out_stack, out_scl, boa_offset,
                   center=None, size_px=None):
        calls.append(out_stack.name)
        label = out_stack.stem  # t1 / t2
        (out_stack).write_bytes((src_dir / f"{label}.tif").read_bytes())
        (out_scl).write_bytes((src_dir / f"{label}_scl.tif").read_bytes())
        return out_stack

    monkeypatch.setattr(sf, "fetch_scene", fake_fetch)
    area = ui.discover_sample_areas(tmp_path / "deployed")[0][0]
    inputs = ui.build_sample_inputs(area)
    assert calls == ["t1.tif", "t2.tif"]
    for key in ("t1", "t2"):
        assert os.path.isfile(inputs[key]["path"])
        assert os.path.isfile(inputs[key]["mask_path"])
        assert inputs[key]["meta"]["count"] == 5


def test_materialise_falls_back_to_cache_when_readonly(tmp_path, monkeypatch):
    import core.sample_fetch as sf
    src_dir = _synthetic_area(tmp_path / "src")
    area_dir = _metadata_only_area(tmp_path / "deployed")
    monkeypatch.setenv("SCD_SAMPLE_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setattr(sf, "_is_writable", lambda folder: False)

    def fake_fetch(urls, bbox, out_stack, out_scl, boa_offset,
                   center=None, size_px=None):
        label = out_stack.stem
        (out_stack).write_bytes((src_dir / f"{label}.tif").read_bytes())
        (out_scl).write_bytes((src_dir / f"{label}_scl.tif").read_bytes())
        return out_stack

    monkeypatch.setattr(sf, "fetch_scene", fake_fetch)
    dest = sf.materialise_sample_area(area_dir)
    assert dest == tmp_path / "cache" / "synthetic_lake"
    for name in ("t1.tif", "t2.tif", "t1_scl.tif", "t2_scl.tif",
                 "metadata.json"):
        assert (dest / name).is_file(), name
    assert not list(area_dir.glob("*.tif"))  # read-only dir untouched
