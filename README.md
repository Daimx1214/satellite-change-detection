# Satellite Image Change Detection System

Compare two satellite images of the same place, taken in different years, and see exactly what changed on the ground — how much the built-up area grew, whether water increased or decreased, and how much vegetation was gained or lost. The result is a coloured change map, numbers in hectares, and a ready-to-download PDF report.

![Python](https://img.shields.io/badge/Python-3.10%2B-0B3D91)
![Streamlit](https://img.shields.io/badge/Streamlit-web%20app-FC3D21)
![Data](https://img.shields.io/badge/Data-Sentinel--2%20L2A-0B3D91)
![Tests](https://img.shields.io/badge/tests-86%20passing-2ea44f)

**Live demo:** https://daim-satellite-change-detection.streamlit.app/ — open it in your browser, choose a sample area on the Home page, and the result is created automatically (the satellite images download on first use). You can also run the app locally with the steps below.

## What it does

You give the app two images of the same place from two different dates. It cleans both images, removes clouds, lines them up pixel for pixel, compares every pixel, and then sorts the changed pixels into vegetation, built-up area and water. At the end you get:

- a **change map** showing where the change happened,
- **statistics** — changed pixels, percentage of the valid area, hectares and km²,
- an interactive viewer to compare the before and after images, and
- a **PDF report** you can download and submit as it is.

If you do not have your own images, the Home page has four ready-made study areas. Press **"View this area's result"** on any card and the full result is created automatically. Nothing to set, nothing to upload.

## Sample study areas and measured results

All four areas use real Sentinel-2 Level-2A scenes. The numbers below come from actual runs of this app with its default settings, not from estimates.

| Study area | Dates compared | Changed area | % of valid area | Headline finding |
|---|---|---:|---:|---|
| Dubai, UAE (urban growth) | 26 Sep 2019 → 29 Sep 2024 | 1,248.15 ha | 10.49% | Large areas of new development and changed coastline/shallow water over five years |
| Lake Mead, USA (water loss) | 8 Sep 2019 → 22 Sep 2022 | 589.73 ha | 4.93% | Water area fell by a net **592.71 ha**, matching the well-known drop in the lake level |
| Rondônia, Brazil (deforestation) | 29 Aug 2019 → 22 Aug 2024 | 2,639.12 ha | 22.39% | Vegetation fell by a net **833.95 ha** — the strongest change signal of the four areas |
| Sindh, Pakistan (2022 flood) | 18 Sep 2021 → 10 Sep 2022 | 2,638.86 ha | 18.33% | Water area rose by a net **424.05 ha** after the 2022 monsoon floods |

Full per-area tables, parameters and class-wise areas are in [`outputs/sample-results/RESULTS.md`](outputs/sample-results/RESULTS.md).

## How it works

1. **Upload** — two GeoTIFF/PNG/JPG images with their dates, sensor and band mapping. The app checks the files properly by opening them, not just by looking at the extension.
2. **Clean** — digital numbers are converted to surface reflectance, and clouds, cloud shadow and snow are masked out on both dates using the Sentinel-2 SCL layer (or Landsat QA_PIXEL).
3. **Align** — if the images are georeferenced they are reprojected onto one grid; otherwise ORB feature matching with RANSAC aligns them, and the match is only accepted if there are at least 30 inliers and the alignment error is 1.5 pixels or less.
4. **Enhance** — true-colour, colour-infrared and SWIR composites for viewing. This step is only for your eyes; the analysis never uses enhanced images.
5. **Detect change** — Change Vector Analysis (CVA) magnitude by default, with differencing and ratio options. The threshold is chosen by Otsu's method, or mean + k·sigma, or set manually. Small specks are removed with morphological opening/closing and a minimum object size.
6. **Classify** — changed pixels are labelled using spectral indices: NDVI for vegetation, NDBI for built-up area, MNDWI for water. Where rules overlap, water wins over built-up, and built-up wins over vegetation.
7. **Report** — statistics, charts, an interactive map viewer, and a PDF report with the method, parameters and limitations written out, so the result can be reproduced.

One rule the whole design follows: there are always two copies of every image. The **analysis copy** stays as float32 reflectance and is never contrast-stretched. The **display copy** is an 8-bit enhanced image for viewing only. Mixing these two up is the most common way change detection results quietly go wrong, so the code keeps them apart.

## Features

1. **Image upload** with validation, metadata, overlap check and SHA-256 fingerprint
2. **Preprocessing** — reflectance conversion, cloud masking, denoising, histogram matching
3. **Registration** — georeferenced reprojection or ORB + RANSAC feature alignment
4. **Enhancement** — display composites, percentile stretch, gamma, CLAHE, unsharp masking
5. **Change detection** — CVA, differencing or ratio; Otsu / mean + k·sigma / manual threshold
6. **Change map** — binary, class and magnitude views with legend, opacity control and PNG/GeoTIFF/CSV export
7. **Vegetation analysis** — NDVI gain, loss and net area (ExG/VARI approximation for plain RGB photos, clearly labelled)
8. **Urban expansion analysis** — NDBI built-up rule, with a plain warning where it can confuse bare soil with buildings
9. **Water change analysis** — MNDWI with NDWI fallback when SWIR is not available
10. **Statistics** — pixels, percent, hectares, km², per-class table, and accuracy metrics when a ground-truth mask is supplied
11. **Interactive viewer** — side-by-side, swipe comparison, overlay, pixel inspector, Plotly zoom
12. **PDF report generation** — A4 report with inputs, method, parameters, results and limitations

The interface is in simple English, opens in a NASA-style theme (NASA Blue `#0B3D91`, NASA Red `#FC3D21` accents, deep-space navy), and has three more themes in the picker: Dark Premium, Blue Professional and Purple Gradient.

## Accuracy check (OSCD benchmark)

To check the method against labelled data, it was evaluated on the OSCD dataset (24 Sentinel-2 city pairs with pixel-level urban-change labels). Parameters were tuned on the 14 training cities only, then the 10 test cities were run once:

| Metric | Test result |
|---|---:|
| Precision | 0.5006 |
| Recall | 0.3623 |
| F1 score | 0.4204 |
| IoU | 0.2661 |
| Overall accuracy | 0.9484 |
| Cohen's Kappa | 0.3941 |

An F1 of 0.42 is modest, and that is expected: this is classical thresholding, not a trained neural network, and OSCD labels only urban change. Overall accuracy looks high mostly because most pixels do not change, which is exactly why F1 and IoU are reported as the headline numbers. Details, tuning table and sensitivity analysis: [`outputs/oscd-benchmark/BENCHMARK.md`](outputs/oscd-benchmark/BENCHMARK.md).

## Tech stack

| Part | Used |
|---|---|
| Language | Python 3.10+ |
| Web app | Streamlit |
| Raster data | rasterio, NumPy, SciPy, pandas |
| Image processing | OpenCV (headless), scikit-image, Pillow |
| Charts | Matplotlib, Plotly |
| PDF report | ReportLab |
| Tests | pytest (86 tests) |

## Project structure

```
satellite-change-detection/
├── app.py                  # Streamlit entry point (Home page)
├── ui_common.py            # themes, shared layout and session helpers
├── pages/                  # 1 Upload ... 9 PDF Report
├── core/                   # pipeline modules, no Streamlit imports
│   ├── io.py               # reading and validating images
│   ├── preprocess.py       # reflectance, masks, denoising
│   ├── registration.py     # reprojection and ORB + RANSAC alignment
│   ├── enhance.py          # display composites and enhancement
│   ├── indices.py          # NDVI, NDWI, MNDWI, NDBI
│   ├── change.py           # CVA, thresholding, cleanup
│   ├── classify.py         # vegetation / built-up / water classes
│   ├── stats.py            # areas, percentages, hectares
│   ├── evaluate.py         # precision, recall, F1, IoU, Kappa
│   ├── report.py           # PDF report builder
│   └── sample_fetch.py     # downloads sample scenes when not bundled
├── data/sample/            # sample area metadata (scenes fetched on first use)
├── outputs/                # measured results and OSCD benchmark tables
├── docs/                   # dataset register and test log
├── scripts/                # data download, sample runs, benchmark, QA
├── tests/                  # pytest suite
├── requirements.txt
├── run_windows.bat         # Windows launcher
└── START-HERE.txt          # plain-English start guide
```

## Run it locally

**Windows (easiest):** double-click `run_windows.bat`. It sets everything up and opens the app in your browser. If a `wheels` folder is present next to it, installation works fully offline — useful on a slow connection.

**Manual setup (Windows):**

```bat
cd satellite-change-detection
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m streamlit run app.py
```

**Linux / macOS:**

```bash
cd satellite-change-detection
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

Then open http://localhost:8501 if the browser does not open by itself. On the Home page, press **"View this area's result"** on the Dubai card to see a complete result, then walk through pages 1–9.

Note: the sample GeoTIFFs are not stored in this repository. The first time you open a sample area, the app downloads the same Sentinel-2 scenes from the public source and caches them, so the first load needs internet and takes a little longer. The downloaded crop was checked byte-for-byte against the original files, so the numbers match the table above.

Run the tests with:

```bash
python -m pytest -q tests
```

## Deploy on Streamlit Community Cloud

1. Fork or clone this repository to your GitHub account.
2. Go to [share.streamlit.io](https://share.streamlit.io) and sign in with GitHub.
3. Click **Create app**, choose this repository, branch `main`, main file `app.py`.
4. Pick an app name and click **Deploy**.

No secrets or API keys are needed. `requirements.txt` and `.streamlit/config.toml` are already set up.

## Data sources and credits

- **Sentinel-2 Level-2A** surface reflectance and SCL masks, accessed through the Earth Search STAC catalogue of Sentinel-2 cloud-optimised GeoTIFFs. Contains modified Copernicus Sentinel data 2019, 2021, 2022 and 2024.
- **OSCD** — Daudt, Le Saux, Boulch & Gousseau, "Urban change detection for multispectral Earth observation using convolutional neural networks", IGARSS 2018. Used here only for evaluation; the dataset itself is not included in this repository.
- Scene IDs, dates, cloud percentages and checksums for every sample pair are recorded in [`docs/Dataset_Register.md`](docs/Dataset_Register.md).

## Honest limitations

- Threshold-based detection is sensitive to the threshold. The sensitivity analysis in the benchmark folder shows how much the result moves when it changes.
- NDBI can confuse bare soil and sand with built-up area, especially in dry regions like Dubai. The app says so on the Analysis page instead of hiding it.
- MNDWI can confuse shadow with water, and NDVI follows the crop calendar, so same-season image pairs matter.
- Optical satellites cannot see through cloud. For flood mapping, radar data (Sentinel-1) would be better and is planned as future work.
- At 10 m resolution one pixel covers 100 m², so single houses and narrow streets are not resolved.
- The system detects that the surface changed; it cannot tell you why. That part still needs a human who knows the area.

## Author

**Daim Ali**
Roll Number: 2024-UAM-1809
Department of Computer Science
Muhammad Nawaz Sharif University of Agriculture, Multan
Subject: Digital Image Processing

Built as a Digital Image Processing project. Questions and suggestions are welcome through GitHub issues.
