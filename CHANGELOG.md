# Changelog

## Deployed sample fix + live link — 22 December 2026
- Live app: https://daim-satellite-change-detection.streamlit.app/
- Fixed deployed Home showing "No sample areas were found": sample
  discovery no longer requires local GeoTIFFs, so the four areas are
  listed from metadata.json and scenes download on first use via
  core/sample_fetch.py (temp-cache fallback if app dir is read-only).
- QA: 86 pytest passed; deployed-state simulation (metadata only)
  fetched Dubai scenes and reproduced 124,815 px / 10.49% / 1,248.15 ha.

## FINAL v4 — NASA theme + full English UI — 22 December 2026
User ask: NASA ki websites jaisa colour combination, sahi sa, full 100%.
- New 4th theme **🚀 NASA**, now the DEFAULT: authentic NASA Blue
  #0B3D91 primary, NASA Red #FC3D21 accent only (hero stripe, h2
  underlines, metric top border, sidebar edge, progress), deep space
  navy #000814/#061A40 sidebar + starfield hero, white cards on
  #F6F7F9. `.streamlit/config.toml` now NASA light base.
- Fixed primary-button label contrast (markdown p inside button) and
  sidebar theme-picker readability on dark sidebar (all themes).
- Other 3 themes unchanged; Okabe-Ito map colours unchanged.
- All app UI text converted to simple professional English (hero, steps,
  sample cards, buttons, page help boxes, legend, empty states, theme
  picker, START-HERE.txt, README) — no Roman Urdu left in the UI.
- QA: compileall clean, 82 pytest passed (NASA palette/contrast/AppTest
  included), boot HTTP 200, screenshots theme-nasa*.png viewed,
  Dubai numbers unchanged (124,815 px / 10.49% / 1,248.15 ha).

## FINAL v3 — 3 colour themes — 21 December 2026
User verdict on v2 colours: "Color change kro sahi sa kro sara k sara".
Complete theme system, core/data/results unchanged:
- Three themes applied to everything (sidebar, background, cards,
  headings, buttons, metric cards, explanation boxes, stepper/progress,
  tables, Plotly chart colours via dynamic `ui.PALETTE`):
  **Dark Premium** (new default, #0B0F14 bg, #151D27 cards, #22C55E
  emerald), **Blue Professional** (#EEF5FF bg, #2563EB royal blue, navy
  sidebar), **Purple Gradient** (#F3EFFF bg, #7C3AED violet, purple
  gradient sidebar/hero). `.streamlit/config.toml` now Dark Premium base.
- Visible picker: big theme buttons on Home + 🎨 Colour theme selectbox
  in sidebar; choice persists in session state (survives Reset).
- Okabe-Ito map class colours unchanged, legend in plain words.
- Contrast-tested themes (`tests/test_themes.py`), screenshots of Home
  in all 3 themes + Dubai result/statistics in Dark Premium
  (`screenshots/theme-*.png`), Dubai numbers unchanged
  (124,815 px / 10.49% / 1,248.15 ha).

## FINAL v2 — UI redesign — 21 December 2026
User verdict on FINAL v1 UI: colours wrong, confusing. Presentation layer
rebuilt, core/data/results unchanged:
- Light premium theme (#F5F8FC background, white cards, #0B2545 navy
  sidebar, #0B7A73 teal primary); `.streamlit/config.toml` light base.
  Okabe-Ito class colours kept for maps, legend in plain words.
- Home: hero + one-line Roman Urdu explanation, 3-step "kaise kaam karti
  hai", 4 sample cards (thumbnail, plain description, dates, measured
  % changed headline, big "▶ Is area ka result dekho" button), result
  summary (T1/T2/change map + 3 big numbers + Results/Viewer/Report).
- Plain page names + "Is page par kya hota hai?" box on every page,
  "Agla step →" button at the end of every page, advanced controls in
  "Advanced settings" expanders.
- `run_windows.bat`: tries `python` first then `py -3`; offline install
  from `wheels/` if present, else online with timeout/retries; pauses
  on error. New `START-HERE.txt` (Roman Urdu steps + manual commands).
- Before/after screenshots in `screenshots/`; QA re-run (see QA_REPORT).

## FINAL — 21 December 2026
Complete version addressing v1 feedback ("not right, not complete"):
- Real Sentinel-2 L2A sample data bundled: 4 study areas (Dubai urban
  2019→2024, Lake Mead water 2019→2022, Rondônia vegetation 2019→2024,
  Sindh flood 2021→2022), SCL masks, metadata with product IDs/cloud %/
  verified BOA offset/SHA-256. Download reproducible via
  `scripts/download_sample_data.py` (Earth Search STAC).
- One-click sample demo on Home/Upload + "Load + run full pipeline";
  app numbers match `scripts/run_sample_areas.py` exactly.
- Measured results for all 4 areas in `outputs/sample-results/`
  (figures, class-map GeoTIFF, stats CSV, parameters, Ch. 9 PDF report
  per area, RESULTS.md with honest interpretation).
- OSCD benchmark measured: tuned on 14 train cities (mean+1.5σ,
  min-object 20, train F1 0.3081), evaluated once on 10 test cities
  (micro F1 0.4204, IoU 0.2661, OA 0.9484, Kappa 0.3941).
- Documents: project report PDF + DOCX, presentation PPTX,
  dataset register, test log (`docs/`).
- Audit fixes: mask-before-denoise (no cloud bleed), finite-only
  histogram matching, SWIR composite B11/B8/B4, class map partitions
  flagged change, stale-state invalidation, working threshold reset,
  registration match count + adjustable acceptance limits, missing
  blueprint blocks (swipe/histograms/sensitivity/relative %/mean NDVI/
  class bar chart/index panels), real product metadata in PDF report,
  guarded empty states (no raw tracebacks), session-JSON completeness.
- UI polish: hero, sample cards with thumbnails, stepper with progress,
  metric cards, empty states with next action.
- INSTALL.md + run_windows.bat + run_linux_mac.sh.
- Tests: 60 passed (48 v1 + 12 sample-loader/core-fix).

## v1 — 21 December 2026 (morning)
Code-only Streamlit app per blueprint (12 features, 9 pages + Home),
48 tests passing, synthetic QA smoke. Rejected by user as incomplete:
no real data, results, benchmark, or documents.
