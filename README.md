# Satellite Image Change Detection System — FINAL v4 (NASA theme)

> **Read `START-HERE.txt` first.** On Windows, just double-click
> `run_windows.bat`; the app opens in your browser. Then click
> **"View this area's result"** on any area card — the result is
> generated automatically.

**v4 NASA theme + English UI (22 December 2026):** the app now opens in
the **NASA** theme — the colour combination of NASA's website
(nasa.gov): NASA Blue `#0B3D91`, NASA Red `#FC3D21` (accent stripe and
underlines only), deep-space navy sidebar and starfield hero, white
cards on a light grey background. There are 4 theme buttons on the Home
page and a **Colour theme** picker in the left menu (sidebar) — **4
complete themes** applied to the whole app: **NASA** (default),
**Dark Premium** (black and emerald green), **Blue Professional**
(light blue, royal blue), and **Purple Gradient**. Map class colours
are unchanged so the legend keeps its meaning. Theme screenshots are in
`screenshots/theme-*.png` (NASA: `theme-nasa.png`). All app text is in
simple, clear English.

**v2 redesign (21 December 2026):** simple page names (Upload Images,
Clean Images, Align Images, Enhance Photos, Find Changes, Analysis,
Results, Map Viewer, PDF Report), a 3-step guide and sample cards with
result headlines on Home, a result summary with earlier/later images,
change map and headline numbers, a plain-language legend (Vegetation
increased, Built-up area increased, Water decreased...), advanced
sliders inside expanders, and `run_windows.bat` now tries `python`
first and installs offline when a `wheels` folder is present. Core
logic, data and measured numbers are unchanged. In the GitHub/deployed
copy the sample GeoTIFFs are not committed; on first use the app
downloads the same scenes from the public Sentinel-2 source
(`core/sample_fetch.py`; the fetched crop was verified identical to the
bundled file). Before/after screenshots are in `screenshots/`.


**Complete final version (21 December 2026).** This package contains the
working Streamlit application **plus** real downloaded Sentinel-2 sample
data, measured results, the OSCD benchmark evaluation, and the project
documents — everything in Blueprint §1.4. It opens populated: one click on
a sample study area runs the full pipeline offline.

## Quick start (sample demo, offline)

```bash
cd satellite-change-detection
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

Or double-click `run_windows.bat` (Windows) / `./run_linux_mac.sh`
(Linux/macOS). See `INSTALL.md` for details and troubleshooting.
On the Home page press **"View this area's result"** on any sample card,
then walk pages 1–9 (Upload Images → Clean Images → Align Images → Enhance Photos →
Find Changes → Analysis → Results → Map Viewer → PDF Report).

## What's inside

| Path | Contents |
|---|---|
| `app.py`, `pages/`, `ui_common.py` | Streamlit app: Home + 9 pages, one-click sample demo |
| `core/` | Pure pipeline modules (no Streamlit imports) |
| `data/sample/` | **4 real Sentinel-2 L2A pairs** (Dubai urban, Lake Mead water, Rondônia vegetation, Sindh 2022 flood) with SCL masks + `metadata.json` (product IDs, dates, cloud %, BOA offset, SHA-256) |
| `outputs/sample-results/` | Measured results per area: true-colour/magnitude/binary/class-map figures, class-map GeoTIFF, `stats.csv`, `parameters.json`, Ch. 9 `report.pdf`, `RESULTS.md` summary |
| `outputs/oscd-benchmark/` | OSCD evaluation: tuning on 14 train cities, one test run on 10 cities, sensitivity plot, success/failure figures, `BENCHMARK.md` |
| `docs/` | `Project_Report.pdf` + editable `.docx`, `Presentation.pptx`, `Dataset_Register.md`, `Test_Log.md` |
| `scripts/` | `download_sample_data.py`, `run_sample_areas.py`, `run_oscd_benchmark.py`, `make_documents.py`, `qa_smoke.py` |
| `tests/` | pytest suite (unit + AppTest + sample loader) |
| `QA_REPORT.md`, `CHANGELOG.md` | Audit/QA record and version history |

## Measured headline results (real data, blueprint defaults)

| Area | Dates | Changed | % of valid | ha |
|---|---|---:|---:|---:|
| Dubai (urban) | 2019-09-26 → 2024-09-29 | 124,815 px | 10.49 | 1,248.15 |
| Lake Mead (water) | 2019-09-08 → 2022-09-22 | 58,973 px | 4.93 | 589.73 |
| Rondônia (vegetation) | 2019-08-29 → 2024-08-22 | 263,912 px | 22.39 | 2,639.12 |
| Sindh (2022 flood) | 2021-09-18 → 2022-09-10 | 263,886 px | 18.33 | 2,638.86 |

OSCD test set (10 cities, parameters tuned on train only):
**Precision 0.5006, Recall 0.3623, F1 0.4204, IoU 0.2661, OA 0.9484,
Kappa 0.3941** (micro-average; macro F1 0.2863). Full tables and honest
interpretation: `outputs/sample-results/RESULTS.md` and
`outputs/oscd-benchmark/BENCHMARK.md`.

Attribution: Contains modified Copernicus Sentinel data 2019, 2021, 2022,
2024. OSCD: Daudt et al. (2018), via Hugging Face `hkristen/oscd`
(CC-BY-NC-SA-4.0); the OSCD dataset itself is not bundled — see
`scripts/run_oscd_benchmark.py --download`.

---
A Streamlit web application that takes two satellite images of the same place
captured at different times, aligns them, finds what changed, classifies the
change (vegetation, built-up area, water), computes statistics in pixels,
percent and hectares, lets the user explore the results interactively, and
exports a PDF report.

**Data policy:** only real, openly available satellite data and published
methods. No placeholder results. Every number in a report must come from your
own runs on real downloaded scenes. Synthetic data is used only inside the
test suite / QA smoke script, clearly labelled, to verify the code mechanics.

## Install and run

Requires Python 3.10+ (developed/tested on Python 3.12.3).

```bash
cd satellite-change-detection
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

Then open the URL Streamlit prints (usually http://localhost:8501).

If `rasterio` fails to install on your operating system, create a conda
environment and install it from conda-forge: `conda install -c conda-forge rasterio`.

Run the tests:

```bash
python -m pytest -q tests
python scripts/qa_smoke.py       # synthetic end-to-end QA (labelled synthetic)
```

## Getting real data (Blueprint Ch. 3)

Use two groups: (A) labelled benchmarks for measuring accuracy and (B) raw
archives to build your own study areas. Record every file in the Dataset
Register (template below).

| Dataset | Provider | Content | Resolution | Use |
|---|---|---|---|---|
| Sentinel-2 L2A | Copernicus Data Space Ecosystem (browser.dataspace.copernicus.eu); ESA | Multispectral surface reflectance + SCL cloud mask | 10/20/60 m, 290 km swath | Primary source for vegetation, urban, water |
| Landsat 8/9 C2 L2 | USGS EarthExplorer (earthexplorer.usgs.gov) | Surface reflectance + QA_PIXEL mask | 30 m, since 2013 | Longer time spans, water/vegetation trends |
| OSCD | Daudt, Le Saux, Boulch, Gousseau (IGARSS 2018) | 24 Sentinel-2 city pairs, 13 bands, 2015–2018, pixel-level urban-change labels; 14 train / 10 test | 10 m, ~600×600 px | Quantitative evaluation of urban change |
| LEVIR-CD | Chen & Shi, Remote Sensing 12(10):1662 (2020) | 637 RGB pairs, building-change labels | 0.5 m, 1024×1024 | RGB pipeline test |
| WHU-CD | Ji, Wei, Lu, IEEE TGRS 57(1):574–586 (2019) | Aerial imagery, Christchurch 2012/2016 | 0.075 m | Optional RGB test (tile it) |
| SpaceNet 7 | Van Etten et al., CVPR 2021 | ~100 areas, monthly mosaics ~2 years | 4 m | Optional urban growth |

**Important limitation:** OSCD labels only urban change. It has no ground truth
for vegetation or water, so OSCD proves urban/general change quality;
vegetation and water are validated visually against true-colour imagery,
index histograms, and documented events (e.g. a flood).

### Downloading Sentinel-2 (Copernicus Data Space)

1. Create a free account on the Copernicus Data Space Ecosystem and open the Copernicus Browser.
2. Draw your area of interest (AOI) as a polygon or rectangle.
3. Choose Sentinel-2, processing level L2A, maximum cloud cover 10% (raise only if necessary).
4. Pick the earlier date range, search, check the true-colour preview. Write the product name, tile ID, acquisition date and cloud percentage into the Dataset Register.
5. Download the product (.SAFE/.zip). Repeat for the later date — same relative orbit / same tile if possible.
6. Inside the product: `GRANULE/<id>/IMG_DATA/R10m` and `R20m` (JP2). Needed: B02 (blue), B03 (green), B04 (red), B08 (NIR) from R10m; B11 (SWIR1) and SCL from R20m.
7. Bring 20 m layers to the 10 m grid: B11 bilinear, SCL nearest neighbour (class codes must never be interpolated). Or run everything at 20 m. Document your choice.
8. Stack bands into one multiband GeoTIFF per date and crop both dates to the same AOI. Stay under roughly 2000×2000 px per run.

### Downloading Landsat (USGS EarthExplorer)

1. Create a free USGS EROS account and open EarthExplorer.
2. Set search area, date range and cloud-cover filter.
3. Data Sets → Landsat → Landsat Collection 2 Level-2 → Landsat 8-9 OLI/TIRS C2 L2.
4. Download SR_B2 (blue), SR_B3 (green), SR_B4 (red), SR_B5 (NIR), SR_B6 (SWIR1) and QA_PIXEL.
5. Reflectance = DN × 0.0000275 − 0.2. Both dates must use the same collection.

### OSCD

1. Obtain it from its official distribution (authors' page / IEEE DataPort, referenced in Daudt et al. 2018).
2. The archive has 13 Sentinel-2 bands per date per city, one change label per city, and train/test city lists.
3. Tune thresholds on the **train** cities; use **test** cities once, for final numbers. Never tune on the test set.
4. Convert each label to binary (1 = change, 0 = no change) aligned to your image grid.
5. Run `python scripts/run_oscd_benchmark.py <folder> --split test` (see the script docstring for the expected folder layout). It reports per-pair TP/FP/FN/TN, micro-averaged metrics (counts summed first) and macro F1.

### Choosing good scenes (rules)

- Same season, same sensor, same tile or orbit.
- Cloud cover under 10% over your AOI, not only over the full tile.
- Avoid snow; avoid dates immediately after heavy rain (soil moisture changes brightness).
- Time gap long enough for real change (months to years), short enough to avoid total land-cover turnover.
- Record everything in the Dataset Register.

### Recommended study areas

| Scenario | Expected change | Sensor | Pair design |
|---|---|---|---|
| Pakistan 2022 monsoon floods (Sindh, Dadu/Kachho) vs pre-flood | Water gain | Sentinel-2 L2A (Landsat if cloudy) | Late Aug/early Sep 2022 vs same weeks 2021; least cloudy day, rely on cloud mask |
| Fast-growing city (e.g. an OSCD city such as Dubai or Hong Kong) | Urban expansion | Sentinel-2 L2A | 2–3 years apart, same season |
| Reservoir/lake with changing level (e.g. Lake Mead) | Water loss | Landsat 8/9 or Sentinel-2 | Same month, years apart |
| Agricultural/forest area (Punjab irrigated plains; Rondônia deforestation) | Vegetation gain/loss | Sentinel-2 L2A | Same season, consecutive years |

## Architecture

Layered: Streamlit presentation (9 pages + Home, sidebar stepper) →
controller (session state, validation, invalidation, caching) → pure-Python
core modules with **no Streamlit imports** (testable, reusable from the OSCD
CLI script).

```
satellite-change-detection/
├── app.py                  # Streamlit entry (st.navigation + st.Page, Home)
├── ui_common.py            # shared palette/CSS/session helpers
├── requirements.txt
├── README.md
├── .streamlit/config.toml  # theme (Ch. 7) + maxUploadSize = 500
├── pages/                  # 1_Upload … 9_Report
├── core/                   # io, preprocess, registration, enhance, indices,
│                           # change, classify, stats, evaluate, report
├── tests/                  # test_core (T05,T08,T10–T15) + indices/registration/change/stats
├── scripts/                # run_oscd_benchmark.py, qa_smoke.py (synthetic QA)
├── data/                   # your downloaded scenes (git-ignored)
└── outputs/                # change maps, CSVs, PDF reports (git-ignored)
```

**Golden rule:** two copies of every image exist — an analysis copy
(reflectance, float32, NaN = invalid, never contrast-stretched) and a display
copy (8-bit, enhanced). Change detection always uses the analysis copy.
Enhancement is only for the eye.

## The 12 features

1. **Satellite Image Upload** — T1/T2 GeoTIFF/PNG/JPG, optional SCL/QA + ground-truth mask, dates, sensor, band mapping, BOA offset, open-file validation, metadata, overlap, Ready badge, SHA-256.
2. **Image Preprocessing** — reflectance conversion, valid masks both dates, masked-% table, denoise (median/Gaussian), histogram matching, display stretch, histograms, log.
3. **Image Registration** — Auto / Georeference (reproject: bilinear bands, nearest masks) / Feature-based ORB + RANSAC (homography or affine), inlier/RMSE acceptance, checkerboard/swipe/blink/matched points, override.
4. **Image Enhancement** — display-only composites (true-colour, colour-infrared, SWIR), percentile stretch, gamma, brightness/contrast, CLAHE, unsharp, white balance; same parameters both dates.
5. **Change Detection** — CVA magnitude (default), single-band/index differencing, ratio; Otsu / mean + k·sigma / manual threshold; morphology + minimum object size; magnitude histogram with threshold.
6. **Change Map Generation** — binary / class (5 classes + other) / magnitude-heat tabs, overlay opacity, legend with %, class toggles, PNG (200 dpi) / GeoTIFF / GeoJSON / CSV exports.
7. **Vegetation Change Analysis** — NDVI (RGB: approximate ExG/VARI, labelled), gain/loss/net areas, dNDVI histogram.
8. **Urban Expansion Analysis** — NDBI (+ BUI option), requires SWIR/NIR/red/green; disabled with explanation for RGB; bare-soil confusion note.
9. **Water Body Change Detection** — MNDWI > 0 default, NDWI fallback without SWIR, fixed/Otsu/manual threshold, gain/loss, components.
10. **Statistical Analysis** — valid/changed/%/ha/km², per-class table + CSV, magnitude stats, components, per-index means, 4×4 grid heat, ground-truth evaluation (Precision/Recall/F1/IoU/OA/Kappa) when a mask is supplied.
11. **Interactive Visualization** — layer picker, side-by-side, swipe (streamlit-image-comparison with blend fallback), overlay/outline, Plotly zoom/pan, pixel inspector, PNG download.
12. **Report Generation** — ReportLab PDF (A4, light theme) with cover, executive summary, input data, method + parameters, preprocessing/registration, images, change detection/map, vegetation/urban/water, statistics (+evaluation), interpretation/limitations/warnings, reproducibility; plus ZIP of maps/CSV/GeoTIFF/GeoJSON/parameters.

## Formulas, bands and defaults (Ch. 6)

Band assignment — Sentinel-2: blue B02, green B03, red B04, NIR B08, SWIR1 B11,
mask SCL. Landsat 8/9: blue SR_B2, green SR_B3, red SR_B4, NIR SR_B5,
SWIR1 SR_B6, mask QA_PIXEL. (Verify against your product.)

- Reflectance: Sentinel-2 `(DN + BOA offset) / 10000` (BOA offset 0, or −1000
  for processing baseline ≥ 04.00); Landsat `DN × 0.0000275 − 0.2` (fill 0 →
  NaN); Generic RGB `value / 255` (not physical reflectance — warning shown).
- NDVI = (NIR − Red)/(NIR + Red) · NDWI = (Green − NIR)/(Green + NIR) ·
  MNDWI = (Green − SWIR1)/(Green + SWIR1) · NDBI = (SWIR1 − NIR)/(SWIR1 + NIR) ·
  BUI = NDBI − NDVI · ExG = 2G − R − B · VARI = (G − R)/(G + R − B).
- Division by zero / NaN input → NaN (never 0); NaN pixels are excluded from
  all statistics. Percent with no valid pixels is shown as "not defined".
- Resampling: reflectance/indices bilinear; class codes/masks/labels nearest
  neighbour; display downsampling area averaging.
- Valid masks: SCL removes 0, 1, 3, 8, 9, 10 and (default) 11 snow/ice;
  QA_PIXEL bits 0–5 (fill, dilated cloud, cirrus, cloud, cloud shadow, snow).
- Class rules (later overrides earlier: vegetation < urban < water):
  1 vegetation gain (dNDVI > +0.2 and NDVI(T2) > 0.3, #009E73),
  2 vegetation loss (dNDVI < −0.2 and NDVI(T1) > 0.3, #D55E00),
  3 urban expansion (not built-up T1, built-up T2, #CC79A7),
  4 water gain (#56B4E9), 5 water loss (#E69F00), 6 other change (#F0E442),
  0 no change / invalid (transparent).
- Defaults (all adjustable in the UI): median kernel 3 (3/5), snow masking on,
  ORB features 5000 (1000–20000), match ratio 0.75 (0.6–0.9), RANSAC 3.0 px
  (1–8), accept inliers ≥ 30 / RMSE ≤ 1.5 px, CLAHE clip 2.0 / tiles 8,
  percentile stretch 2–98, threshold Otsu (or mean + k·sigma, k = 2.0,
  0.5–4.0, or manual), morphology 3×3 (3/5), minimum object 5 px (1–100),
  vegetation NDVI threshold 0.3 (0.1–0.6), dNDVI 0.2 (0.05–0.5), water
  threshold 0.0 (−0.3–0.3), built-up NDBI 0 / NDVI cap 0.2, overlap
  requirement 60% (30–100), cloud-masked warning 30% (5–60).

Defaults are starting points from common practice, not guaranteed optimal for
your area. Tune on OSCD training cities, fix them, evaluate once on test.

## Known limitations (Ch. 14 — say these before your examiner does)

- Classical thresholding is sensitive to the threshold; the sensitivity analysis shows how much.
- Spectral-index rules are heuristic. NDBI confuses built-up with bare soil, especially in arid regions; MNDWI can confuse shadow with water; NDVI is affected by crop calendar.
- Seasonal and illumination effects are reduced by same-season pairs and surface reflectance, but not eliminated.
- Optical data cannot see through clouds (relevant to monsoon floods). Radar (Sentinel-1) would help and is future work.
- Resolution limits: at 10 m a pixel is 100 m²; individual houses or narrow rivers are not resolved. At 30 m (Landsat) even more so.
- No causal interpretation: the system detects spectral change, not the reason for it.
- OSCD ground truth covers only urban change; vegetation/water are validated qualitatively plus documented events.
- Registration for non-georeferenced images depends on texture; featureless scenes (desert, water, snow) can fail.
- Single date pair only: no time-series trend analysis.

Future work: Siamese CNNs (Daudt et al. 2018) trained on OSCD vs this
classical baseline; Sentinel-1 radar for flood mapping; time-series analysis;
pseudo-invariant-feature normalisation; cloud-optimised GeoTIFF/STAC access;
GeoJSON vector outputs (already exported).

## Final verification checklist (Ch. 15)

Data
- [ ] Every dataset in the Dataset Register with source, ID, date, cloud %, download date.
- [ ] Study-area pairs same sensor, same season; cloud share acceptable.
- [ ] OSCD: tuned on training pairs only; test pairs used once.
- [ ] Attribution lines for Copernicus / USGS / dataset papers in the report.

Correctness
- [ ] Sentinel-2 BOA offset handled per processing baseline.
- [ ] Landsat scale factors 0.0000275 and −0.2 applied.
- [ ] Band mapping checked (B08, B04, B03, B11 for Sentinel-2).
- [ ] 20 m layers resampled to 10 m (bilinear bands, nearest SCL/labels).
- [ ] Analysis never uses CLAHE/stretched images.
- [ ] Invalid pixels NaN/masked in all statistics; denominators printed.
- [ ] Hectares from real pixel size in a projected CRS.
- [ ] All 8 unit tests pass; manual tests T01–T20 logged.

Results
- [ ] Every number produced by your own run (copy from CSV, not by hand).
- [ ] Thresholds/parameters listed next to results.
- [ ] At least two failure cases shown and explained.
- [ ] Overall Accuracy never reported alone; F1 and IoU shown.

Interface and report
- [ ] All 12 features reachable and demonstrated.
- [ ] Colours follow Ch. 7; every map has a legend.
- [ ] PDF opens, no empty pages, page numbers correct, figures sharp.
- [ ] Spelling and units checked (ha, km², px, m).

Presentation
- [ ] Live demo on a pre-downloaded pair (do not depend on internet).
- [ ] Backup: exported PDF report and screenshots.
- [ ] You can explain every formula in Ch. 6 and answer Ch. 17 questions.

## Dataset Register template (Appendix A)

| Role | Source | Product / scene ID | Tile / path-row | Date | Cloud % | Downloaded | File(s) | Notes |
|---|---|---|---|---|---|---|---|---|
| Study area T1 |  |  |  |  |  |  |  |  |
| Study area T2 |  |  |  |  |  |  |  |  |
| OSCD train |  |  |  |  |  |  |  |  |
| OSCD test |  |  |  |  |  |  |  |  |

Roles: study-area pair(s), OSCD training pairs (tuning), OSCD test pairs
(final numbers only), optional LEVIR-CD/WHU-CD RGB tests.

Attribution lines to include in your report:

- "Contains modified Copernicus Sentinel data" (Sentinel-2 derived products).
- "Landsat data courtesy of the U.S. Geological Survey."
- OSCD: Daudt, Le Saux & Boulch (2018), *Urban change detection for
  multispectral Earth observation using convolutional neural networks*, IGARSS.

## Testing

```bash
python -m pytest -q tests        # unit tests incl. blueprint T05,T08,T10–T15
python scripts/qa_smoke.py       # synthetic end-to-end pipeline QA (labelled)
```

Test cases T01–T20 (Blueprint Ch. 11.1): T01 reject non-image, T02 date order,
T03 no overlap, T04 different band counts, T05 mask classes, T06 Sentinel-2
reflectance, T07 Landsat conversion, T08 known shift, T09 no texture,
T10 identical images, T11 known block, T12 NDVI hand value, T13 zero
denominator, T14 each class fires, T15 stats by hand, T16 no valid pixels,
T17 PDF created, T18 reproducibility, T19 large image display, T20 reset.
Log manual runs (date, tester, pass/fail, notes/fix) before submission.

## Viva pointers (Ch. 17)

Be ready to explain: why T1 must be earlier (gain vs loss direction); why
clouds are masked on both dates; why histogram matching can erase real change;
why analysis never uses enhanced images; CVA magnitude and Otsu thresholding;
ORB + Lowe ratio + RANSAC and RMSE/inlier acceptance; each index formula and
its pitfalls (NDBI bare soil, MNDWI shadow, NDVI crop calendar); why OA alone
is misleading and F1/IoU are headline metrics; micro- vs macro-averaging;
train/test discipline on OSCD; hectares from projected-CRS pixel area; the
limitations above and the future-work list.

## Security / privacy

Uploads are validated by opening them (not just extension), stored in a
per-session temporary directory deleted on reset, never evaluated with
pickle/eval, and user paths are never put into shell commands.
