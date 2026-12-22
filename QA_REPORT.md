# QA Report — FINAL v2, redesigned UI (21 December 2026)

## v2 redesign QA
- Before screenshots taken from the old dark UI; after screenshots
  (Home, Dubai result, Results, Map Viewer, Analysis) in `screenshots/`
  and visually inspected: light theme, readable contrast, no cut-off
  metric values after fixes, images load, plain-language legend.
- Dubai one-click result in the redesigned app: 124,815 changed pixels,
  10.49%, 1,248.15 ha — identical to script results.
- Full pytest suite, AppTest Home + 9 pages (empty + sample-loaded),
  compileall and Streamlit boot HTTP 200 re-verified for v2
  (counts in the delivery note / CHANGELOG).

# QA Report — FINAL version (21 December 2026)

v1 was rejected by the user as incomplete (code-only: no real data, no
results, no benchmark, no documents, empty app on first open). This FINAL
version completes every Blueprint §1.4 deliverable. All numbers below are
measured; synthetic data appears only in tests/QA smoke, labelled.

## What was incomplete in v1 and is now fixed
1. **No real data** → 4 real Sentinel-2 L2A pairs bundled in
   `data/sample/` (Dubai urban 2019→2024, Lake Mead water 2019→2022,
   Rondônia vegetation 2019→2024, Sindh flood 2021→2022), SCL masks,
   metadata.json with product IDs, tile, cloud %, verified BOA offset
   (-1000 all scenes; Earth Search COG pre-subtraction documented),
   SHA-256. Reproducible: `scripts/download_sample_data.py`.
2. **Empty app** → one-click sample cards (Home + Upload, thumbnails,
   dates, expected change) + "Load + run full pipeline"; all 9 pages
   work offline. App one-click numbers match
   `scripts/run_sample_areas.py` **exactly** for all 4 areas (verified).
3. **No results** → `outputs/sample-results/`: per-area true-colour,
   magnitude, binary, class-map (200 dpi, legend) figures, class-map
   GeoTIFF, stats.csv, parameters.json, 13-page Ch. 9 PDF report,
   RESULTS.md. Headline: Dubai 124,815 px changed (10.49%, 1,248.15 ha,
   Otsu t=0.1950, masked 1.68%); Lake Mead 58,973 (4.93%, 589.73 ha,
   water-loss class 380.94 ha, water net -592.71 ha); Rondônia 263,912
   (22.39%, 2,639.12 ha, vegetation-loss class 803.08 ha, veg net
   -833.95 ha); Sindh 263,886 (18.33%, 2,638.86 ha, water-gain class
   393.75 ha, water net +424.05 ha). Artefacts documented honestly
   (Dubai sand-NDBI/sea-brightness, Mead shoreline mislabel, Rondônia
   cleared-land "urban"+smoke, Sindh turbid-water partial MNDWI).
4. **No benchmark** → OSCD measured (`outputs/oscd-benchmark/`):
   source Hugging Face hkristen/oscd (CC-BY-NC-SA-4.0, official
   14 train / 10 test). Tuned on train only: mean+1.5σ, min-object 20,
   train micro-F1 0.3081 (Otsu best 0.1827). Test once: micro
   P 0.5006 / R 0.3623 / F1 0.4204 / IoU 0.2661 / OA 0.9484 /
   Kappa 0.3941, macro F1 0.2863. Sensitivity plot + 3 success /
   3 failure figures with explanations. Dataset not bundled (license).
5. **No documents** → `docs/Project_Report.pdf` (27 pp) + editable
   `.docx` (291 paragraphs, 27 tables), `docs/Presentation.pptx`
   (14 slides, speaker notes all slides), `Dataset_Register.md`,
   `Test_Log.md` (T01–T20). Every number sourced from generated CSVs.
6. **Audit gaps fixed**: mask-before-denoise (cloud bleed), finite-only
   histogram matching, SWIR composite B11/B8/B4, class map partitions
   flagged change, stale-state invalidation, working threshold reset,
   registration match count + adjustable acceptance limits, missing
   blueprint blocks (swipe, before/after histograms, Detect sensitivity
   table, Analysis relative %/mean NDVI/bars, Statistics class bar +
   largest component ha, Report index panels + dNDVI histogram), real
   product ID/tile/cloud in PDF input table, guarded empty states (no
   raw tracebacks), session-JSON completeness, deprecations removed.
7. **Install/run**: INSTALL.md, run_windows.bat, run_linux_mac.sh.

## Final QA (measured, 21 Dec 2026)
- compileall: clean. **pytest: 70 passed** (48 v1 + 12 sample-loader/
  core-fix + 10 final-package completeness).
- AppTest: Home + 9 pages empty AND sample-populated, no exceptions;
  Detect + Generate-PDF buttons exercised.
- Streamlit headless boot: HTTP 200. Screenshots visually verified
  (Home, Home results, Statistics, Detect).
- Synthetic qa_smoke: all assertions passed (labelled synthetic).
- run_sample_areas.py rerun: identical numbers; app == script exactly.
- OSCD script clean rerun: identical numbers; micro sums, macro F1,
  sensitivity and BENCHMARK.md cross-checked against CSVs.
- PDFs: Project_Report 27 pp A4; 4 area reports 13 pp each.
  DOCX/PPTX open via python-docx/python-pptx + LibreOffice.
- FINAL zip unzipped to clean /tmp copy: pytest + qa_smoke +
  sample-pipeline smoke rerun from clean copy (see zip note below).

## Remaining user-only items
Supervisor name (blank line on report cover), university submission
formatting if required, optional own study-area scenes via Copernicus/
EarthExplorer accounts, manual confirmation of test-log items marked
Pass* (T01–T04, T18–T20). Known limitations are documented in
README/RESULTS/BENCHMARK/report Ch. 7 (classical thresholding, NDBI
bare-soil confusion, optical cloud limits, OSCD urban-only labels).

---
## v1 QA record (superseded, kept for history)

Built exactly per `Satellite_Change_Detection_Project_Blueprint.pdf` (50 pages).
This report records what was built, what was tested, and what still needs the
user's real downloaded scenes/accounts. **No real-data accuracy is claimed** —
spec implementation and tests below are what was verified. Synthetic data was
used only in tests/QA fixtures, clearly labelled.

Date: 2026-12-21 · Python 3.12.3 · numpy 2.5.5 · scipy 1.18.1 · opencv 5.1.0 ·
scikit-image 0.26.0 · rasterio 1.5.2 · matplotlib 3.11.2 · reportlab 5.1.3 ·
streamlit 1.68.0 (all installed from `requirements.txt` into project `.venv`,
which is git-ignored and excluded from the zip; no package failed to install).

## What was built (file by file)

- `app.py` — Streamlit entry, `st.navigation` + `st.Page`, Home (hero, 9-step
  workflow, supported-data table, quick-start, session JSON save/load, editable
  student/supervisor/university/version/date footer; author prefilled
  "Daim Ali", institution "Muhammad Nawaz Sharif University of Agriculture,
  Multan", supervisor blank — no invented names) + 9 pages; sidebar stepper,
  status ticks, Reset session.
- `ui_common.py` — shared helper (allowed addition): Ch.7 palette/CSS, dark
  text on teal buttons, session-state guards, prerequisite empty-states,
  invalidation of later steps + amber notice, friendly errors (traceback
  logged, never shown raw), params JSON save/load, per-session temp dir
  deleted on reset.
- `.streamlit/config.toml` — exact theme (`base="dark"`, `primaryColor="#22D3C5"`,
  `backgroundColor="#0A0F1C"`, `secondaryBackgroundColor="#121A2B"`,
  `textColor="#E8EEF9"`, `font="sans serif"`) and `maxUploadSize=500`.
- `requirements.txt` — exactly the 13 blueprint packages.
- `pages/1_Upload.py` — T1/T2 cards, tif/tiff/png/jpg, optional SCL/QA +
  ground-truth expander, date pickers, sensor dropdown, band-mapping expander
  prefilled per sensor (S2 B02/B03/B04/B08/B11; Landsat SR_B2..B6; RGB), BOA
  offset, open-file validation, metadata, percentile thumbnails, geographic
  overlap, validation panel (T1<T2 error, same-sensor warning, band-count
  error, overlap <60% adjustable 30–100 error, CRS/pixel-size/geographic-CRS
  warnings + UTM note), Ready badge, Continue disabled until pass, metadata
  comparison table, SHA-256 stored.
- `pages/2_Preprocess.py` — reflectance (S2 (DN+BOA)/10000, Landsat
  DN×0.0000275−0.2 fill→NaN, generic /255), valid masks both dates, masked-%
  table (nodata/cloud/shadow/snow/valid), warn >30% adjustable, no-mask
  warning, denoise none/median 3|5/Gaussian σ0.8–1.5 d1.0, histogram matching
  default OFF multispectral / ON generic RGB, 2–98 display stretch,
  before/after, per-band histograms, log, Apply; analysis float32 NaN vs
  display uint8 separate (golden rule).
- `pages/3_Register.py` — Auto/Georeference/Feature-based, Homography/Affine,
  ORB 5000 (1000–20000), ratio 0.75 (0.6–0.9), RANSAC 3.0 (1–8), accept
  inliers ≥30 / RMSE ≤1.5, metric cards, checkerboard/swipe-blend/blink/
  matched-points tabs, Run/Accept/Override checkbox, warped footprint invalid,
  common-crop option, Path A reproject bilinear bands / nearest masks,
  already-aligned grid assertion.
- `pages/4_Enhance.py` — permanent DISPLAY ONLY caption, true-colour /
  colour-infrared (NIR,R,G) / SWIR composites, percentile 2–98, gamma 0.5–2
  d1, brightness −50..50, contrast 0.5–2, CLAHE clip 2 tiles 8, unsharp
  radius 1 amount 0.5, white balance, same params both dates, R/G/B histogram
  tabs, Reset/Apply both/Save enhanced downloads.
- `pages/5_Detect_Change.py` — CVA default / single-band-or-index
  differencing / ratio, band checkboxes default blue,green,red,nir,swir1
  (RGB: r,g,b), Otsu / mean+kσ k=2 (0.5–4) / manual, morphology 3|5, min
  object 5 (1–100), Run, magnitude + binary thumbnails, histogram with
  threshold line + t + % flagged, sensitivity note, binary/class (5+other)/
  magnitude-heat-viridis tabs, overlay opacity 70 (0–100), legend with %,
  class toggles, exports PNG 200 dpi with legend / GeoTIFF uint8 CRS+transform
  / GeoJSON shapes / CSV.
- `pages/6_Analysis.py` — Vegetation|Urban|Water tabs, availability banner or
  disabled reason, index T1|T2|change shared scale, Ch.6.4 sliders + reset,
  metric cards area T1/T2/gain/loss/net/percent, bar chart in class colours,
  method+limitations expander (formula/pitfalls). Veg NDVI + RGB ExG/VARI
  approximate label, thr 0.3 / dNDVI 0.2, mean NDVI, dNDVI histogram. Urban
  requires SWIR/NIR/red/green, RGB disabled, NDBI 0 / NDVI cap 0.2, BUI
  option, bare-soil note. Water MNDWI>0, NDWI fallback, fixed/Otsu/manual
  (−0.3..0.3), components count, RGB disabled.
- `pages/7_Statistics.py` — headline cards valid/changed/%/ha/km², per-class
  table pixels/ha/% + CSV, magnitude mean/std + threshold, components +
  largest region, per-index means T1/T2, magnitude histogram threshold marked,
  4×4 grid heat %, evaluation only if GT (TP/FP/FN/TN, Precision/Recall/F1/
  IoU/OA/Kappa, OA-misleading note). Rounding: counts with separators, % 2dp,
  ha 2dp, units everywhere; percent undefined → "not defined"; zero change → 0.
- `pages/8_Viewer.py` — layer picker (T1, T2, preprocessed, registered,
  enhanced, magnitude, binary, class, NDVI, MNDWI, NDBI), side-by-side, swipe
  via streamlit-image-comparison with blend-slider fallback (never crashes),
  overlay opacity + outline mode, Plotly zoom/pan, pixel inspector (row/col,
  geo coords, T1/T2 values, indices, magnitude, class), display downsample
  ~1600 px, legend, PNG download, coordinates/scale strip.
- `pages/9_Report.py` — title/author/institution/supervisor/study-area/logo
  form, Ch.9 section checklist, page-count estimate, warnings summary,
  Generate PDF + Download PDF + Download ZIP (maps, CSV, GeoTIFF, GeoJSON,
  params JSON).
- `core/` — pure functions, no Streamlit imports; `core/__init__.py` re-exports
  the Appendix B API (`import core; core.ndvi(...)` etc.): `io.py`
  (read_bands nodata→NaN float32, pixel_area_m2 raising for None/geographic,
  metadata, overlap, SHA-256, GeoTIFF/GeoJSON export), `preprocess.py`
  (SCL bad [0,1,3,8,9,10,11], QA bits 0–5, median denoise, histogram match,
  reflectance conversions), `registration.py` (reproject bilinear/nearest,
  to_uint8 2–98, register_orb Lowe ratio + errors, affine + ECC options, warp,
  footprint, common crop), `enhance.py` (CLAHE LAB, gamma/brightness/contrast/
  unsharp/white-balance/composites), `indices.py` (_nd zero/NaN→NaN, NDVI/
  NDWI/MNDWI/NDBI, ExG/VARI, BUI, water/built-up masks), `change.py` (CVA,
  differencing, ratio, threshold otsu/meank/manual, clean open/close
  8-connectivity min 5, components, grid %), `classify.py` (ids 0–5, priority
  veg<urban<water, invalid=0, other-change class 6, Okabe-Ito colours exact),
  `stats.py`, `evaluate.py` (precision/recall/F1/IoU/OA/Kappa + TP/FP/FN/TN,
  micro/macro), `report.py` (ReportLab Platypus A4 18 mm margins, header/
  footer page numbers, PDF light theme exact, all Ch.9 sections, factual
  auto-sentences only, warnings engine, 200 dpi matplotlib figures).
- `tests/` — `test_core.py` = blueprint T05,T08,T10,T11,T12,T13,T14,T15 with
  same expected values; `test_indices.py`, `test_registration.py`,
  `test_change.py`, `test_stats.py` (extra: reflectance T06/T07, no-valid
  T16, evaluate hand values, other-change, PDF creation T17, identical
  images, uniform-image failure T09, affine, GeoTIFF area rules);
  `test_app_smoke.py` (AppTest empty + populated pages, Detect + Report
  buttons, synthetic state labelled).
- `scripts/run_oscd_benchmark.py` — Ch.10.5 `run_pair` skeleton + CLI,
  micro-average by summing TP/FP/FN/TN first + macro F1, train/test discipline
  documented. `scripts/qa_smoke.py` — synthetic end-to-end QA.
- `README.md` — install/run, Ch.3 downloads (Copernicus + EarthExplorer +
  OSCD), scene rules, study areas, architecture, 12 features, formulas/bands
  Ch.6, limitations Ch.14, checklist Ch.15, dataset register Appendix A,
  attribution, viva Ch.17, testing.
- `data/.gitkeep`, `outputs/.gitkeep`, `.gitignore` (data/* outputs/* except
  .gitkeep, venv, pycache, temp, pytest cache).

## QA loop results (measured)

1. `pip install -r requirements.txt` into `.venv` — all 13 packages installed.
2. `python -m compileall app.py ui_common.py core pages tests scripts` — OK.
3. `python -m pytest -q tests` — **48 passed** (30 core/unit + 18 AppTest).
   First AppTest run found 1 bug (duplicate Plotly element IDs in histogram
   loops); fixed with unique keys; re-run found 1 more (panel key collision
   across Analysis tabs); fixed; final run 48/48. QA → fix → QA loop done.
4. `python scripts/qa_smoke.py` (SYNTHETIC, labelled) — all assertions
   passed: masked cloud 25 px; georef grid assertion; Otsu t=0.0088,
   changed 792 px (5.51%, 7.92 ha), valid 14,375; urban 396 px, water gain
   396 px; evaluation vs synthetic truth P=1.000 R=0.990 F1=0.995 IoU=0.990
   OA=0.999 K=0.995 (TP 792 FP 0 FN 8 TN 13,575); exports PNG 69,125 B,
   GeoTIFF 504 B, GeoJSON 2 features; PDF 281,691 B; ORB shift inliers 3,129,
   RMSE 0.842 px.
5. Streamlit AppTest: Home + all 9 pages empty-state — no exceptions;
   populated synthetic state pages 4–9 — no exceptions; Detect button click
   produced >300 changed px on the synthetic block; Report Generate produced
   a `%PDF` payload.
6. Real server boot: `streamlit run app.py --server.headless true` + curl —
   HTTP 200.
7. Recheck grep pass: all 24 palette/class/PDF hex colours present; defaults
   (ORB 5000, ratio 0.75, RANSAC 3.0, CLAHE 2/8, stretch 2–98, min object 5,
   veg 0.3, dNDVI 0.2) present; no Streamlit imports in core (only a version
   string); no pickle/eval; no placeholder/fake results in app or README;
   requirements/config exact.
8. Super-recheck: zip created excluding `.venv`, `data/*`, `outputs/*`,
   `__pycache__`, `temp/`, `.pytest_cache`; unzipped to a clean /tmp copy and
   pytest re-run from there: **48 passed** again, and qa_smoke passed again. Zip contains 43 files, no venv/pycache/data/outputs content.

## Test log (T01–T20)

| ID | How verified | Result |
|---|---|---|
| T01 reject non-image | open-file validation code + friendly error (manual upload still advised) | code-verified |
| T02 date order | validation error in Upload page | code-verified |
| T03 no overlap | overlap error + Continue disabled | code-verified |
| T04 band counts | validation error | code-verified |
| T05 mask classes | pytest `test_valid_masks` | pass |
| T06 S2 reflectance 0.4 | pytest | pass |
| T07 Landsat 0.35 | pytest | pass |
| T08 known shift | pytest (inliers ≥30, RMSE <1.5) | pass |
| T09 no texture | pytest uniform image raises clear error | pass |
| T10 identical images | pytest zero change | pass |
| T11 known block F1=1 | pytest | pass |
| T12 NDVI 0.6667 | pytest | pass |
| T13 zero denominator NaN | pytest | pass |
| T14 classes 2,1,4,5 | pytest (+ urban 3 extra) | pass |
| T15 stats 10%, 0.1 ha | pytest | pass |
| T16 no valid pixels | pytest percent None → "not defined"; threshold raises clear message | pass |
| T17 PDF created | pytest + qa_smoke + AppTest Generate | pass |
| T18 reproducibility | deterministic pipeline + params/hashes in report; re-run manually with real pair | partial |
| T19 large image | display downsample ~1600 px implemented; test with real 2000×2000 pair | partial |
| T20 reset | reset clears state + deletes temp dir (code) | code-verified |

## Blueprint Ch.15 checklist mapping

Implemented in code/README: BOA offset handling, Landsat factors, band
mapping, bilinear/nearest resampling rules, golden rule, NaN denominators,
projected-CRS hectares, 8 unit tests, OA-never-alone, Ch.7 colours + legends,
PDF page numbers, attribution lines, dataset register template, OSCD
train/test discipline. Still the user's to do with real data: fill the
register, same-season pairs, OSCD tuning/test runs, failure-case write-ups,
live demo pair + backup, viva preparation.

## Known limitations / still needs your real data

- Download real Sentinel-2/Landsat scenes (Copernicus / EarthExplorer
  accounts) and OSCD; no scenes are bundled and no result numbers are faked.
- OSCD benchmark numbers can only come from your OSCD copy via
  `scripts/run_oscd_benchmark.py`.
- Supervisor name, study area, product/tile IDs, cloud % for the register.
- Manual tests T01–T04, T18–T20 should be logged once with real files.
- Classical-method limitations in Ch.14 apply (threshold sensitivity, NDBI
  bare-soil, MNDWI shadow, seasonality, cloud, resolution, no causality).

## Exact run commands

```bash
cd satellite-change-detection
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
python -m pytest -q tests
python scripts/qa_smoke.py
python scripts/run_oscd_benchmark.py <oscd-folder> --split test
```
