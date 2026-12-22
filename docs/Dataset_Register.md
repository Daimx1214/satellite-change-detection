# Dataset Register (filled)

Every dataset used in this project, recorded as downloaded. Candidate scenes
considered during scene search (bbox + datetime + cloud search; pinned pair
chosen for same tile/platform/season and datastrip coverage of the AOI) are
recorded in `data/sample/<area>/search_candidates.json` for each study area.

| Role | Source | Product / scene ID | Tile / path-row | Date | Cloud % | Downloaded | File(s) | Notes |
|---|---|---|---|---|---:|---|---|---|
| dubai_urban T1 | Sentinel-2 L2A via Earth Search STAC (sentinel-cogs) | `S2B_40RBN_20190926_1_L2A` | 40RBN | 2019-09-26 | 1.052 | 2026-12-21 | `data/sample/dubai_urban/t1.tif` + `t1_scl.tif` | BOA offset -1000; CRS EPSG:32640; Contains modified Copernicus Sentinel data 2019, 2024 |
| dubai_urban T2 | Sentinel-2 L2A via Earth Search STAC (sentinel-cogs) | `S2B_40RBN_20240929_0_L2A` | 40RBN | 2024-09-29 | 0.344 | 2026-12-21 | `data/sample/dubai_urban/t2.tif` + `t2_scl.tif` | BOA offset -1000; CRS EPSG:32640; Contains modified Copernicus Sentinel data 2019, 2024 |
| lake_mead_water T1 | Sentinel-2 L2A via Earth Search STAC (sentinel-cogs) | `S2A_11SPA_20190908_1_L2A` | 11SPA | 2019-09-08 | 0.036 | 2026-12-21 | `data/sample/lake_mead_water/t1.tif` + `t1_scl.tif` | BOA offset -1000; CRS EPSG:32611; Contains modified Copernicus Sentinel data 2019, 2022 |
| lake_mead_water T2 | Sentinel-2 L2A via Earth Search STAC (sentinel-cogs) | `S2A_11SPA_20220922_0_L2A` | 11SPA | 2022-09-22 | 0.243 | 2026-12-21 | `data/sample/lake_mead_water/t2.tif` + `t2_scl.tif` | BOA offset -1000; CRS EPSG:32611; Contains modified Copernicus Sentinel data 2019, 2022 |
| rondonia_vegetation T1 | Sentinel-2 L2A via Earth Search STAC (sentinel-cogs) | `S2B_20LMR_20190829_1_L2A` | 20LMR | 2019-08-29 | 0.444 | 2026-12-21 | `data/sample/rondonia_vegetation/t1.tif` + `t1_scl.tif` | BOA offset -1000; CRS EPSG:32720; Contains modified Copernicus Sentinel data 2019, 2024 |
| rondonia_vegetation T2 | Sentinel-2 L2A via Earth Search STAC (sentinel-cogs) | `S2B_20LMR_20240822_0_L2A` | 20LMR | 2024-08-22 | 0.089 | 2026-12-21 | `data/sample/rondonia_vegetation/t2.tif` + `t2_scl.tif` | BOA offset -1000; CRS EPSG:32720; Contains modified Copernicus Sentinel data 2019, 2024 |
| sindh_flood T1 | Sentinel-2 L2A via Earth Search STAC (sentinel-cogs) | `S2A_42RUQ_20210918_1_L2A` | 42RUQ | 2021-09-18 | 0.033 | 2026-12-21 | `data/sample/sindh_flood/t1.tif` + `t1_scl.tif` | BOA offset -1000; CRS EPSG:32642; Contains modified Copernicus Sentinel data 2021, 2022 |
| sindh_flood T2 | Sentinel-2 L2A via Earth Search STAC (sentinel-cogs) | `S2A_42RUQ_20220910_0_L2A` | 42RUQ | 2022-09-10 | 0.024 | 2026-12-21 | `data/sample/sindh_flood/t2.tif` + `t2_scl.tif` | BOA offset -1000; CRS EPSG:32642; Contains modified Copernicus Sentinel data 2021, 2022 |
| OSCD train (14 cities: abudhabi, aguasclaras, beihai, beirut, bercy, bordeaux, cupertino, hongkong, mumbai, nantes, paris, pisa, rennes, saclay_e) | Hugging Face mirror `hkristen/oscd` of the official OSCD archives | `imgs_1_rect` / `imgs_2_rect` + train labels | - | 2015-2018 pairs | - | 2026-12-21 | Not bundled (CC-BY-NC-SA-4.0); re-download with `python scripts/run_oscd_benchmark.py --download --data-dir /tmp/oscd_raw` | Tuning only; bands B02/B03/B04/B08/B11, reflectance = DN/10000 (pre-baseline-04.00 L1C) |
| OSCD test (10 cities: brasilia, chongqing, dubai, lasvegas, milano, montpellier, norcia, rio, saclay_w, valencia) | Hugging Face mirror `hkristen/oscd` of the official OSCD archives | `imgs_1_rect` / `imgs_2_rect` + test labels | - | 2015-2018 pairs | - | 2026-12-21 | Not bundled (CC-BY-NC-SA-4.0) | Evaluated once with the settings chosen on train |

## Attribution

- Contains modified Copernicus Sentinel data 2019, 2022, 2024 (per-area years
  are in each `data/sample/<area>/metadata.json`, with SHA-256 hashes and
  source URLs).
- Landsat data courtesy of the U.S. Geological Survey (supported sensor; no
  Landsat scene is used in the reported results).
- OSCD: Daudt, Le Saux, Boulch & Gousseau (2018), *Urban change detection for
  multispectral Earth observation using convolutional neural networks*, IGARSS
  2018, doi:10.1109/IGARSS.2018.8518015. Mirror `hkristen/oscd`
  (https://huggingface.co/datasets/hkristen/oscd), licence CC-BY-NC-SA-4.0,
  accessed 2026-12-21.

## Notes

- All study-area scenes are processing baseline >= 04.00. Earth Search COGs
  already have the -1000 BOA offset subtracted (`earthsearch:boa_offset_applied:
  true`, verified empirically); `scripts/download_sample_data.py` restored the
  ESA DN convention (+1000 on non-zero DN), so reflectance = (DN - 1000) / 10000.
- Scene rules followed: same sensor/platform/tile/season within each pair,
  scene cloud well under 10%, datastrip coverage of the AOI checked (a clearer
  Rondonia scene was rejected for covering only a sliver of the tile).
