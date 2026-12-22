"""Streamlit AppTest smoke tests with SYNTHETIC session data (labelled synthetic;
verifies pages render and the Detect button works - not a real result)."""
import datetime
import os

import numpy as np
import pytest

import core

ROOT = os.path.join(os.path.dirname(__file__), "..")
NAMES = ["blue", "green", "red", "nir", "swir1"]
VEG = [0.04, 0.08, 0.05, 0.40, 0.15]
WATER = [0.06, 0.08, 0.05, 0.02, 0.01]


def _bands(changes):
    stack = np.zeros((5, 60, 60), "float32")
    for i, v in enumerate(VEG):
        stack[i] = v
    for r0, r1, c0, c1, spec in changes:
        for i, v in enumerate(spec):
            stack[i, r0:r1, c0:c1] = v
    return {n: stack[i] for i, n in enumerate(NAMES)}


def _session():
    from rasterio.crs import CRS
    from rasterio.transform import Affine
    profile = {"driver": "GTiff", "width": 60, "height": 60, "count": 5,
               "dtype": "uint16", "crs": CRS.from_epsg(32642),
               "transform": Affine(10, 0, 500000, 0, -10, 4000000), "nodata": None}
    meta = {"width": 60, "height": 60, "count": 5, "dtype": "uint16",
            "crs": "EPSG:32642", "crs_is_geographic": False,
            "transform": (10, 0, 500000, 0, -10, 4000000), "nodata": None,
            "pixel_size_x": 10.0, "pixel_size_y": 10.0,
            "bounds": (500000, 3999400, 500600, 4000000), "driver": "GTiff"}
    entry = lambda name, date: {"path": f"/tmp/{name}", "name": name,
                                "sha256": "a" * 64, "date": date,
                                "sensor": "Sentinel-2 L2A", "meta": meta,
                                "profile": profile}
    b1 = _bands([]); b2 = _bands([(10, 30, 10, 30, WATER)])
    valid = np.ones((60, 60), bool)
    s1 = np.stack([b1[n] for n in NAMES]); s2 = np.stack([b2[n] for n in NAMES])
    mag, mvalid = core.change_magnitude(s1, s2)
    raw, t = core.threshold_change(mag, mvalid, "otsu")
    binary = core.clean_mask(raw, 5, 3) & mvalid
    cls = core.add_other_change(core.classify_changes(b1, b2, mvalid), binary, mvalid)
    detection = {"mag": mag, "valid": mvalid, "threshold": t, "binary": binary,
                 "class_map": cls, "stats": core.change_stats(binary, mvalid, 100.0),
                 "class_rows": core.class_area_table(cls, mvalid, 100.0),
                 "pix_area": 100.0, "area_note": None,
                 "params": {"method": "CVA", "threshold_method": "otsu"}}
    return {
        "sensor": "Sentinel-2 L2A",
        "inputs": {"t1": entry("t1.tif", datetime.date(2021, 9, 1)),
                   "t2": entry("t2.tif", datetime.date(2023, 9, 1)),
                   "mapping": {n: i + 1 for i, n in enumerate(NAMES)},
                   "boa_offset": 0, "overlap": 1.0, "warnings": []},
        "preprocess": {"bands1": b1, "bands2": b2, "valid": valid, "names": NAMES,
                       "valid1": valid, "valid2": valid,
                       "breakdown1": {"nodata": 0, "cloud": 0, "shadow": 0, "snow": 0, "valid": 100},
                       "breakdown2": {"nodata": 0, "cloud": 0, "shadow": 0, "snow": 0, "valid": 100},
                       "masked_percent": 0.0, "mask_used": (True, True), "log": [],
                       "params": {}},
        "aligned": {"bands1": b1, "bands2": b2, "valid": valid, "names": NAMES},
        "detection": detection,
        "done": {"Upload": True, "Preprocess": True, "Register": True,
                 "Detect Change": True},
    }


def _run(page, session=None):
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(os.path.join(ROOT, page), default_timeout=90)
    for k, v in (session or {}).items():
        at.session_state[k] = v
    at.run()
    assert not at.exception, f"{page}: {[e.value for e in at.exception]}"
    return at


@pytest.mark.parametrize("page", ["app.py", "pages/1_Upload.py", "pages/2_Preprocess.py",
                                  "pages/3_Register.py", "pages/4_Enhance.py",
                                  "pages/5_Detect_Change.py", "pages/6_Analysis.py",
                                  "pages/7_Statistics.py", "pages/8_Viewer.py",
                                  "pages/9_Report.py"])
def test_page_empty_state(page):
    _run(page)


@pytest.mark.parametrize("page", ["pages/4_Enhance.py", "pages/5_Detect_Change.py",
                                  "pages/6_Analysis.py", "pages/7_Statistics.py",
                                  "pages/8_Viewer.py", "pages/9_Report.py"])
def test_page_populated(page):
    _run(page, _session())


def test_detect_button_runs():
    at = _run("pages/5_Detect_Change.py", _session())
    buttons = [b for b in at.button if "Detect change" in b.label]
    assert buttons, "Detect change button not found"
    buttons[0].click().run()
    assert not at.exception, [e.value for e in at.exception]
    det = at.session_state["detection"]
    assert det["stats"]["changed_pixels"] > 300  # synthetic 20x20 water block


def test_report_generate_button():
    at = _run("pages/9_Report.py", _session())
    buttons = [b for b in at.button if "Generate PDF" in b.label]
    assert buttons
    buttons[0].click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.session_state["report_pdf"][:4] == b"%PDF"
