"""FINAL package completeness: real sample data, results, benchmark, docs.

These tests verify the bundled artefacts exist and are internally
consistent. They do not re-download anything and use no synthetic data.
"""
import csv
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
AREAS = ["dubai_urban", "lake_mead_water", "rondonia_vegetation", "sindh_flood"]


@pytest.mark.parametrize("area", AREAS)
def test_sample_area_files_and_metadata(area):
    d = ROOT / "data" / "sample" / area
    meta = json.loads((d / "metadata.json").read_text())
    assert meta["area_id"] == area
    assert meta["sensor"] == "Sentinel-2 L2A"
    assert meta["band_mapping"] == {"blue": 1, "green": 2, "red": 3,
                                    "nir": 4, "swir1": 5}
    for key in ("t1", "t2"):
        assert meta[key]["product_id"].startswith("S2")
        assert meta[key]["boa_add_offset"] in (0, -1000)
        assert (d / meta[key]["file"]).stat().st_size > 100_000
        assert (d / meta[key]["scl_file"]).stat().st_size > 1_000
    assert meta["t1"]["date"] < meta["t2"]["date"]
    assert "Copernicus" in meta["attribution"]


@pytest.mark.parametrize("area", AREAS)
def test_sample_results_exist_and_consistent(area):
    d = ROOT / "outputs" / "sample-results" / area
    for name in ("truecolour_t1.png", "truecolour_t2.png", "magnitude.png",
                 "binary.png", "class_map.png", "class_map.tif",
                 "stats.csv", "parameters.json", "report.pdf"):
        assert (d / name).stat().st_size > 1_000, f"{area}/{name}"
    assert (d / "report.pdf").read_bytes()[:4] == b"%PDF"
    params = json.loads((d / "parameters.json").read_text())
    stats = params["stats"]
    # Class map partitions flagged change: class px sum == changed px.
    assert sum(r[1] for r in params["class_rows"]) == stats["changed_pixels"]
    assert stats["valid_pixels"] > stats["changed_pixels"] > 0


def test_results_and_benchmark_summaries():
    results = (ROOT / "outputs/sample-results/RESULTS.md").read_text()
    for area in AREAS:
        assert area in results
    bench = ROOT / "outputs" / "oscd-benchmark"
    rows = list(csv.DictReader((bench / "test_results.csv").open()))
    cities = [r for r in rows if r.get("city") and "micro" not in r["city"].lower()
              and "macro" not in r["city"].lower()]
    assert len(cities) == 10
    assert (bench / "BENCHMARK.md").stat().st_size > 1_000
    assert (bench / "sensitivity.png").stat().st_size > 1_000
    assert len(list((bench / "examples").glob("*.png"))) >= 6


def test_install_and_run_scripts():
    for name in ("INSTALL.md", "run_windows.bat", "run_linux_mac.sh",
                 "CHANGELOG.md", "QA_REPORT.md", "README.md"):
        assert (ROOT / name).stat().st_size > 100, name
