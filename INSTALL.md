# Install & Run — Satellite Image Change Detection System

Requires **Python 3.10 or newer** (developed/tested on Python 3.12).
Check with `python --version` (Windows) or `python3 --version` (Linux/macOS).
If you don't have Python, install it from https://www.python.org/downloads/
(on Windows, tick **"Add python.exe to PATH"** during setup).

## Fastest way (one click)

- **Windows:** double-click **`run_windows.bat`**
- **Linux / macOS:** run **`./run_linux_mac.sh`** in a terminal
  (first time only: `chmod +x run_linux_mac.sh`)

The script creates a virtual environment (`.venv`), installs everything from
`requirements.txt`, and starts the app. Then open the URL it prints
(usually **http://localhost:8501**). The first run downloads packages and
takes a few minutes; later runs start in seconds. Press `Ctrl+C` in the
terminal to stop the app.

## Manual way

```bash
cd satellite-change-detection
python -m venv .venv                    # Linux/macOS: python3 -m venv .venv
source .venv/bin/activate               # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

## Try the demo (no data download needed)

1. Open the app (Home page).
2. Under **"Try it now — real sample data, one click"**, pick a sample study
   area and press **▶ Load + run full pipeline**.
   The bundled sample areas are real Sentinel-2 scenes under `data/sample/`
   (each with a `metadata.json` recording product IDs, dates, cloud cover and
   attribution). Everything works offline.
3. Read the headline results on Home, then explore:
   **7 Statistics** (areas in hectares, per-class table),
   **8 Viewer** (swipe T1/T2, overlay, pixel inspector),
   **9 Report** (generate + download the PDF and the ZIP of outputs).
4. Or press **Load sample** only, then walk the 9 steps yourself in the
   sidebar — every parameter (thresholds, kernels, masks) is adjustable.

## Using your own scenes

Download a same-sensor, same-season pair (cloud cover under 10% over your
area, roughly 2000 × 2000 px or smaller) from the Copernicus Data Space
Ecosystem (Sentinel-2 L2A) or USGS EarthExplorer (Landsat 8/9 C2 L2) —
step-by-step instructions are in `README.md`. Stack blue/green/red/NIR/SWIR1
into one GeoTIFF per date, keep the SCL (Sentinel-2) or QA_PIXEL (Landsat)
mask raster, and upload both on the **1 Upload** page.

## Run the tests

```bash
python -m pytest -q tests
```

## Troubleshooting

| Problem | Fix |
|---|---|
| `python` not found / wrong version | Install Python 3.10+ from python.org; on Windows re-run the installer and tick "Add python.exe to PATH". On Linux/macOS use `python3`. |
| `rasterio` fails to install (wheel / GDAL errors) | Use conda instead: `conda create -n scd python=3.12`, `conda activate scd`, `conda install -c conda-forge rasterio`, then `pip install -r requirements.txt`. rasterio wheels exist for most platforms, but conda-forge is the reliable fallback. |
| `opencv` / `scikit-image` build errors | Almost always an old Python or pip: upgrade pip first (`python -m pip install --upgrade pip`) and use Python 3.10–3.12. |
| Port 8501 already in use | Another Streamlit app is running. Stop it with `Ctrl+C`, or start on another port: `streamlit run app.py --server.port 8502`. |
| Browser doesn't open automatically | Open http://localhost:8501 manually. The terminal prints the exact URL. |
| "No bundled sample study areas are installed yet" | The `data/sample/` folder is missing or empty in your copy. The app still works with your own uploads; sample areas appear automatically once `data/sample/<area>/metadata.json` (+ GeoTIFFs) exist. |
| Upload rejected / file too large | Upload limit is 500 MB per file (`.streamlit/config.toml`). Crop scenes to your area of interest first — about 2000 × 2000 px per run is the recommended maximum; never load a full 10980 × 10980 Sentinel-2 tile. |
| App is slow / memory errors | Crop to a smaller AOI. Analysis runs at full resolution (float32, 5 bands ≈ 80 MB per 2000 × 2000 image, plus working copies). |
| Windows: script closes immediately | Run it from a terminal (`cmd` → `run_windows.bat`) to read the error, or use the manual steps above. The script pauses on errors so the message stays visible. |
| macOS: "permission denied" for the shell script | Run `chmod +x run_linux_mac.sh` once, then `./run_linux_mac.sh`. |

## Notes

- Uploaded files live in a per-session temporary folder and are deleted on
  **Reset session**; nothing is sent anywhere — the app runs entirely locally.
- Attribution: contains modified Copernicus Sentinel data; Landsat data
  courtesy of the U.S. Geological Survey. Each sample area's
  `metadata.json` carries its own attribution line.
