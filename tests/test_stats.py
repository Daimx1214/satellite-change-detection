import numpy as np
import pytest
import core


def test_no_valid_pixels_percent_not_defined():  # T16
    s = core.change_stats(np.zeros((10, 10), bool), np.zeros((10, 10), bool), 100.0)
    assert s["valid_pixels"] == 0 and s["percent_change"] is None
    assert core.format_percent(s["percent_change"]) == "not defined"
    assert s["changed_area_ha"] == 0.0


def test_evaluate_hand_values():
    pred = np.array([[1, 1], [0, 0]], bool)
    truth = np.array([[1, 0], [1, 0]], bool)   # TP=1 FP=1 FN=1 TN=1
    ev = core.evaluate(pred, truth)
    assert (ev["tp"], ev["fp"], ev["fn"], ev["tn"]) == (1, 1, 1, 1)
    assert ev["precision"] == pytest.approx(0.5)
    assert ev["recall"] == pytest.approx(0.5)
    assert ev["f1"] == pytest.approx(0.5)
    assert ev["iou"] == pytest.approx(1 / 3)
    assert ev["oa"] == pytest.approx(0.5)
    assert ev["kappa"] == pytest.approx(0.0, abs=1e-9)


def test_evaluate_perfect_and_empty():
    a = np.zeros((5, 5), bool); a[:2] = True
    ev = core.evaluate(a, a)
    assert ev["f1"] == 1.0 and ev["iou"] == 1.0 and ev["oa"] == 1.0
    ev0 = core.evaluate(np.zeros((5, 5), bool), np.zeros((5, 5), bool))
    assert ev0["oa"] == 1.0 and ev0["f1"] == 0.0  # no division crash


def test_micro_macro():
    counts = [{"tp": 8, "fp": 2, "fn": 2, "tn": 88},
              {"tp": 2, "fp": 0, "fn": 8, "tn": 90}]
    out = core.micro_macro(counts)
    assert out["totals"] == {"tp": 10, "fp": 2, "fn": 10, "tn": 178}
    assert out["micro"]["precision"] == pytest.approx(10 / 12)
    assert 0 < out["macro_f1"] < 1


def test_class_area_table_and_gain_loss():
    cls = np.zeros((10, 10), "uint8"); cls[:2, :5] = 1; cls[5:, :2] = 4
    rows = core.class_area_table(cls, np.ones((10, 10), bool), 100.0)
    d = {r[0]: r for r in rows}
    assert d["Vegetation gain"][1] == 10 and d["Vegetation gain"][2] == pytest.approx(0.1)
    assert d["Water gain"][1] == 10
    m1 = np.zeros((10, 10), bool); m1[:5] = True
    m2 = np.zeros((10, 10), bool); m2[:7] = True
    gl = core.gain_loss_stats(m1, m2, np.ones((10, 10), bool), 100.0)
    assert gl["gain_pixels"] == 20 and gl["loss_pixels"] == 0
    assert gl["net_ha"] == pytest.approx(0.2)


def test_report_pdf_created(tmp_path):  # T17 (automatable part)
    from core.report import build_report, figure_image
    stats = {"valid_pixels": 10000, "changed_pixels": 1000, "percent_change": 10.0,
             "changed_area_ha": 10.0, "changed_area_km2": 0.1}
    rows = [("Vegetation gain", 500, 5.0, 5.0), ("Water gain", 500, 5.0, 5.0)]
    figs = {"t1": figure_image(np.zeros((20, 20, 3), "uint8"), "T1"),
            "change_map": figure_image(np.zeros((20, 20, 3), "uint8"), "map")}
    out = tmp_path / "report.pdf"
    build_report(str(out), {"title": "Test", "author": "Tester",
                            "date_t1": "2021-09-01", "date_t2": "2023-09-01"},
                 stats=stats, class_rows=rows, figures=figs,
                 parameters={"threshold": "otsu"}, warnings=[])
    data = out.read_bytes()
    assert data.startswith(b"%PDF") and len(data) > 5000
    # page count > 0 via reportlab-independent check
    assert data.count(b"/Type /Page") >= 1 or b"/Pages" in data
