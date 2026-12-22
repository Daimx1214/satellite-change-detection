# OSCD Benchmark Results (Blueprint Chapter 10)

Run date: 2026-12-21. Every number below was measured by `scripts/run_oscd_benchmark.py` on the downloaded data; nothing is hard-coded or copied from a paper.

## Dataset and source

- **Dataset:** Onera Satellite Change Detection (OSCD) — Daudt, Le Saux, Boulch & Gousseau, *Urban Change Detection for Multispectral Earth Observation Using Convolutional Neural Networks*, IGARSS 2018, doi:10.1109/IGARSS.2018.8518015. 24 Sentinel-2 city pairs (2015–2018), 13 bands, binary **urban**-change labels (new buildings/roads).
- **Mirror used:** Hugging Face `hkristen/oscd` (https://huggingface.co/datasets/hkristen/oscd), accessed 2026-12-21; it redistributes the official OSCD zip archives (Images / Train Labels / Test Labels) with the original folder layout.
- **License:** CC-BY-NC-SA-4.0, as declared on the mirror's dataset card. The dataset itself is therefore **not bundled** with this project; only this script, the result tables and the example figures are kept. Re-download with `python scripts/run_oscd_benchmark.py --download --data-dir /tmp/oscd_raw`.
- **Mirrors inspected and rejected** (HF API, same date): `blanchon/OSCD_MSI` and `blanchon/OSCD_RGB` (parquet, license "unknown", no city names, RGB version lacks B08/B11) and `snchen1230/OSCD` (opaque `.bin` chunks, no dataset card or license).
- **Official split (derived from the downloaded label folders):** train (14): abudhabi, aguasclaras, beihai, beirut, bercy, bordeaux, cupertino, hongkong, mumbai, nantes, paris, pisa, rennes, saclay_e; test (10): brasilia, chongqing, dubai, lasvegas, milano, montpellier, norcia, rio, saclay_w, valencia.

## Method (Blueprint 10.2)

Per pair: bands **B02, B03, B04, B08, B11** (blue, green, red, NIR, SWIR1) from the `imgs_1_rect` / `imgs_2_rect` products. In the `_rect` product all bands already share the common 10 m grid (B11, natively 20 m, included); the script still resamples any mismatched band to the B02 grid with bilinear interpolation and reports it. Stored values are Sentinel-2 L1C DN, converted with **reflectance = DN / 10000, BOA_ADD_OFFSET = 0** (correct for these 2015–2018 scenes, which predate processing baseline 04.00; observed DN ranges are listed per pair below). CVA magnitude = Euclidean length of the 5-band change vector (`core.change_magnitude`), thresholded per pair (`core.threshold_change`), cleaned with morphological opening/closing + minimum-object removal (`core.clean_mask`). Labels converted to binary 0/1 (value > 0 = change); prediction, label and validity cropped to their common shape where they differ (reported per pair below).

## Parameter tuning — training pairs only

Grid: Otsu, and mean + k·σ for k = 1, 1.5, …, 4; minimum object size 5 / 10 / 20 px (24 configurations, full table in `train_tuning.csv`). Selection criterion: best **training micro-F1**. Test pairs were not looked at during tuning.

| Method | k | Min px | Precision | Recall | F1 (micro) | IoU | F1 (macro) |
|---|---|---|---|---|---|---|---|
| meank | 1.5 | 20 | 0.2826 | 0.3388 | 0.3081 | 0.1821 | 0.2515 |
| meank | 1.5 | 10 | 0.2698 | 0.3499 | 0.3046 | 0.1797 | 0.2499 |
| meank | 1.5 | 5 | 0.2634 | 0.3546 | 0.3023 | 0.1781 | 0.2484 |
| meank | 2.0 | 5 | 0.3428 | 0.2662 | 0.2997 | 0.1763 | 0.2337 |
| meank | 2.0 | 10 | 0.3503 | 0.2605 | 0.2988 | 0.1756 | 0.2322 |
| meank | 2.0 | 20 | 0.3659 | 0.2487 | 0.2961 | 0.1738 | 0.2288 |
| meank | 1.0 | 20 | 0.2053 | 0.4446 | 0.2808 | 0.1634 | 0.2449 |
| meank | 1.0 | 10 | 0.1964 | 0.4561 | 0.2745 | 0.1591 | 0.2415 |

**Chosen settings:** method = `meank`, k = 1.5, minimum object size = 20 px (training micro-F1 = 0.3081, precision 0.2826, recall 0.3388).

### Sensitivity (training, Blueprint 10.3)

At the chosen minimum object size (20 px), varying k trades precision against recall as expected — see `sensitivity.csv` and `sensitivity.png`:

| k | Precision | Recall | F1 | IoU |
|---|---|---|---|---|
| 1.0 | 0.2053 | 0.4446 | 0.2808 | 0.1634 |
| 1.5 | 0.2826 | 0.3388 | 0.3081 | 0.1821 |
| 2.0 | 0.3659 | 0.2487 | 0.2961 | 0.1738 |
| 2.5 | 0.4548 | 0.1870 | 0.2651 | 0.1528 |
| 3.0 | 0.5576 | 0.1396 | 0.2233 | 0.1257 |
| 3.5 | 0.6450 | 0.1097 | 0.1875 | 0.1035 |
| 4.0 | 0.7135 | 0.0901 | 0.1600 | 0.0869 |
| Otsu | 0.1115 | 0.5049 | 0.1827 | 0.1006 |

![Sensitivity](sensitivity.png)

## Test results — evaluated once with the chosen settings

| Pair (city) | TP | FP | FN | TN | Precision | Recall | F1 | IoU | OA | Kappa |
|---|---|---|---|---|---|---|---|---|---|---|
| brasilia | 757 | 1642 | 4485 | 196193 | 0.3155 | 0.1444 | 0.1981 | 0.1100 | 0.9698 | 0.1849 |
| chongqing | 8504 | 5847 | 20133 | 362636 | 0.5926 | 0.2970 | 0.3956 | 0.2466 | 0.9346 | 0.3651 |
| dubai | 12302 | 7107 | 36387 | 434920 | 0.6338 | 0.2527 | 0.3613 | 0.2205 | 0.9114 | 0.3230 |
| lasvegas | 26948 | 5867 | 18322 | 538847 | 0.8212 | 0.5953 | 0.6902 | 0.5270 | 0.9590 | 0.6689 |
| milano | 740 | 2524 | 1679 | 299167 | 0.2267 | 0.3059 | 0.2604 | 0.1497 | 0.9862 | 0.2536 |
| montpellier | 6034 | 1417 | 7020 | 177655 | 0.8098 | 0.4622 | 0.5885 | 0.4170 | 0.9561 | 0.5672 |
| norcia | 57 | 6414 | 1170 | 85144 | 0.0088 | 0.0465 | 0.0148 | 0.0075 | 0.9183 | -0.0076 |
| rio | 2051 | 2473 | 6501 | 139353 | 0.4534 | 0.2398 | 0.3137 | 0.1860 | 0.9403 | 0.2856 |
| saclay_w | 181 | 20745 | 4837 | 413869 | 0.0086 | 0.0361 | 0.0140 | 0.0070 | 0.9418 | -0.0045 |
| valencia | 60 | 3467 | 909 | 213572 | 0.0170 | 0.0619 | 0.0267 | 0.0135 | 0.9799 | 0.0199 |
| **Micro-average (test)** | 57634 | 57503 | 101443 | 2861356 | 0.5006 | 0.3623 | 0.4204 | 0.2661 | 0.9484 | 0.3941 |

**Macro F1 (mean of per-pair F1): 0.2863.** Micro-average sums TP/FP/FN/TN over all test pairs first, then computes metrics (Blueprint 10.2 step 4). Full machine-readable table: `test_results.csv`.

### How to read these numbers (honest expectation)

OSCD is a hard benchmark: labelled change is a very small fraction of pixels, and a classical unsupervised method (CVA + global threshold) cannot distinguish new buildings from seasonal vegetation change, soil-moisture/brightness shifts, shadows or small misregistration, so it produces many false positives. A **modest F1 is normal and expected** for this method class (Blueprint 10.2, "What to expect"); published supervised Siamese-network methods trained on OSCD score considerably higher. Overall Accuracy is dominated by the huge no-change class and must never be quoted alone — Precision, Recall, F1, IoU and Kappa describe the change class. The labels also cover **urban change only**: real vegetation/water change is labelled "no change" here and counts against this method as false positives.

## Example figures

### Best test pairs (success examples)

![lasvegas](examples/success_lasvegas.png)

**lasvegas** (20150820 / 20180205), F1 = 0.6902 (P = 0.8212, R = 0.5953, TP = 26948, FP = 5867, FN = 18322): missed change (false negatives) dominates. Large new housing blocks built on bare desert give a strong, high-contrast spectral change with little vegetation seasonality to confuse the threshold; missed pixels are mostly block interiors/edges whose spectra resemble the surrounding soil. Panels: T1, T2, prediction, OSCD label, and error map (TP green, FP red, FN yellow).

![montpellier](examples/success_montpellier.png)

**montpellier** (20150812 / 20171030), F1 = 0.5885 (P = 0.8098, R = 0.4622, TP = 6034, FP = 1417, FN = 7020): missed change (false negatives) dominates. The dominant labelled change is the wide diagonal infrastructure corridor (bare earth in T1, built surface in T2), which the CVA magnitude captures well; false negatives concentrate on the corridor margins and a north-eastern development blob. Panels: T1, T2, prediction, OSCD label, and error map (TP green, FP red, FN yellow).

![chongqing](examples/success_chongqing.png)

**chongqing** (20170414 / 20180402), F1 = 0.3956 (P = 0.5926, R = 0.2970, TP = 8504, FP = 5847, FN = 20133): missed change (false negatives) dominates. New blue-roofed industrial buildings are partly captured, but many labelled blocks are only partially detected (yellow interiors), and vegetation/bare-plot changes add false positives, so recall stays low despite decent precision. Panels: T1, T2, prediction, OSCD label, and error map (TP green, FP red, FN yellow).

### Worst test pairs (failure examples)

![saclay_w](examples/failure_saclay_w.png)

**saclay_w** (20160315 / 20170829), F1 = 0.0140 (P = 0.0086, R = 0.0361, TP = 181, FP = 20745, FN = 4837): false positives dominate. March 2016 vs August 2017: the large red false-positive blobs sit on the agricultural fields at the top and bottom of the scene — crop phenology / bare-soil rotation between seasons, which OSCD does not label — while the small labelled urban changes in the centre are mostly missed (yellow). Panels: T1, T2, prediction, OSCD label, and error map (TP green, FP red, FN yellow).

![norcia](examples/failure_norcia.png)

**norcia** (20150711 / 20171018), F1 = 0.0148 (P = 0.0088, R = 0.0465, TP = 57, FP = 6414, FN = 1170): false positives dominate. July 2015 vs October 2017: false positives follow the surrounding farmland parcels whose colour flips with harvest/bare soil, dwarfing the small scattered labelled changes in the town, almost all of which are missed. Panels: T1, T2, prediction, OSCD label, and error map (TP green, FP red, FN yellow).

![valencia](examples/failure_valencia.png)

**valencia** (20160730 / 20171107), F1 = 0.0267 (P = 0.0170, R = 0.0619, TP = 60, FP = 3467, FN = 909): false positives dominate. July 2016 vs November 2017 with very little labelled change (969 px): scattered false positives in the south-eastern fields and one large bright-surface blob centre-left (season/illumination difference) overwhelm the thin, road-like labelled changes, which are mostly missed. Panels: T1, T2, prediction, OSCD label, and error map (TP green, FP red, FN yellow).

## Per-pair provenance notes

### train

- **abudhabi** (20160120 / 20180328): imgs_1_rect shape (799, 785), DN range [276, 8153]; imgs_2_rect shape (799, 785), DN range [865, 6806]; label train_labels/abudhabi/cm/cm.png shape (799, 785), values [0.0, 255.0], change px 23592 (3.76%).
- **aguasclaras** (20150916 / 20171015): imgs_1_rect shape (471, 525), DN range [409, 10998]; imgs_2_rect shape (471, 525), DN range [406, 17260]; label train_labels/aguasclaras/cm/cm.png shape (471, 525), values [0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0, 11.0, 12.0, 13.0, 14.0, 16.0, 17.0, 18.0, 21.0, 22.0, 23.0, 24.0, 25.0, 26.0, 28.0, 29.0, 30.0, 31.0, 32.0, 33.0, 34.0, 42.0, 44.0, 45.0, 48.0, 50.0, 51.0, 59.0, 64.0, 66.0, 69.0, 70.0, 71.0, 75.0, 76.0, 77.0, 80.0, 81.0, 83.0, 86.0, 89.0, 90.0, 91.0, 96.0, 100.0, 101.0, 103.0, 112.0, 113.0, 114.0, 115.0, 116.0, 118.0, 122.0, 125.0, 126.0, 127.0, 128.0, 130.0, 131.0, 133.0, 134.0, 135.0, 140.0, 141.0, 143.0, 146.0, 148.0, 150.0, 151.0, 152.0, 153.0, 154.0, 159.0, 160.0, 163.0, 164.0, 167.0, 168.0, 169.0, 170.0, 172.0, 173.0, 175.0, 177.0, 179.0, 180.0, 181.0, 184.0, 185.0, 186.0, 187.0, 189.0, 191.0, 192.0, 193.0, 194.0, 195.0, 197.0, 198.0, 200.0, 201.0, 202.0, 203.0, 204.0, 205.0, 206.0, 207.0, 208.0, 209.0, 210.0, 211.0, 212.0, 213.0, 214.0, 215.0, 216.0, 217.0, 218.0, 219.0, 220.0, 221.0, 222.0, 223.0, 224.0, 225.0, 226.0, 227.0, 228.0, 229.0, 230.0, 231.0, 232.0, 233.0, 234.0, 235.0, 236.0, 237.0, 238.0, 239.0, 240.0, 241.0, 242.0, 243.0, 244.0, 245.0, 246.0, 247.0, 248.0, 249.0, 250.0, 251.0, 252.0, 253.0, 254.0, 255.0], change px 4614 (1.87%).
- **beihai** (20161209 / 20180309): imgs_1_rect shape (902, 772), DN range [103, 7822]; imgs_2_rect shape (902, 772), DN range [20, 9348]; label train_labels/beihai/cm/cm.png shape (902, 772), values [0.0, 255.0], change px 17318 (2.49%).
- **beirut** (20150820 / 20171003): imgs_1_rect shape (1180, 1070), DN range [0, 18094]; imgs_2_rect shape (1180, 1070), DN range [0, 8522]; label train_labels/beirut/cm/cm.png shape (1180, 1070), values [0.0, 255.0], change px 33918 (2.69%).
- **bercy** (20161130 / 20170829): imgs_1_rect shape (395, 360), DN range [12, 7551]; imgs_2_rect shape (395, 360), DN range [199, 22425]; label train_labels/bercy/cm/cm.png shape (395, 360), values [0.0, 255.0], change px 1046 (0.74%).
- **bordeaux** (20160504 / 20171026): imgs_1_rect shape (517, 461), DN range [1, 24275]; imgs_2_rect shape (517, 461), DN range [4, 28000]; label train_labels/bordeaux/cm/cm.png shape (517, 461), values [0.0, 255.0], change px 2380 (1.00%).
- **cupertino** (20150918 / 20180326): imgs_1_rect shape (1015, 788), DN range [1, 17367]; imgs_2_rect shape (1015, 788), DN range [154, 27112]; label train_labels/cupertino/cm/cm.png shape (1015, 788), values [0.0, 255.0], change px 18942 (2.37%).
- **hongkong** (20160927 / 20180323): imgs_1_rect shape (695, 540), DN range [151, 6151]; imgs_2_rect shape (695, 540), DN range [121, 4933]; label train_labels/hongkong/cm/cm.png shape (695, 540), values [0.0, 255.0], change px 13379 (3.56%).
- **mumbai** (20151130 / 20180319): imgs_1_rect shape (858, 557), DN range [141, 4863]; imgs_2_rect shape (858, 557), DN range [201, 5472]; label train_labels/mumbai/cm/cm.png shape (858, 557), values [0.0, 255.0], change px 12244 (2.56%).
- **nantes** (20150821 / 20171014): imgs_1_rect shape (522, 582), DN range [0, 22129]; imgs_2_rect shape (522, 582), DN range [0, 21404]; label train_labels/nantes/cm/cm.png shape (522, 582), values [0.0, 255.0], change px 3449 (1.14%).
- **paris** (20161130 / 20171107): imgs_1_rect shape (408, 390), DN range [0, 29643]; imgs_2_rect shape (408, 390), DN range [94, 9341]; label train_labels/paris/cm/cm.png shape (408, 390), values [0.0, 255.0], change px 458 (0.29%).
- **pisa** (20150704 / 20180211): imgs_1_rect shape (776, 718), DN range [221, 7414]; imgs_2_rect shape (776, 718), DN range [50, 9764]; label train_labels/pisa/cm/cm.png shape (776, 718), values [0.0, 255.0], change px 9130 (1.64%).
- **rennes** (20150821 / 20170621): imgs_1_rect shape (339, 563), DN range [38, 22375]; imgs_2_rect shape (339, 563), DN range [163, 20959]; label train_labels/rennes/cm/cm.png shape (339, 563), values [0.0, 255.0], change px 4932 (2.58%).
- **saclay_e** (20160315 / 20170829): imgs_1_rect shape (639, 688), DN range [138, 18061]; imgs_2_rect shape (639, 688), DN range [265, 20506]; label train_labels/saclay_e/cm/cm.png shape (639, 688), values [0.0, 255.0], change px 4346 (0.99%).
### test

- **brasilia** (20150916 / 20171017): imgs_1_rect shape (433, 469), DN range [85, 14140]; imgs_2_rect shape (433, 469), DN range [167, 13729]; label test_labels/brasilia/cm/cm.png shape (433, 469), values [0.0, 255.0], change px 5242 (2.58%).
- **chongqing** (20170414 / 20180402): imgs_1_rect shape (730, 544), DN range [197, 5038]; imgs_2_rect shape (730, 544), DN range [187, 7192]; label test_labels/chongqing/cm/cm.png shape (730, 544), values [0.0, 255.0], change px 28637 (7.21%).
- **dubai** (20151211 / 20180330): imgs_1_rect shape (774, 634), DN range [674, 28000]; imgs_2_rect shape (774, 634), DN range [618, 6920]; label test_labels/dubai/cm/cm.png shape (774, 634), values [0.0, 255.0], change px 48689 (9.92%).
- **lasvegas** (20150820 / 20180205): imgs_1_rect shape (824, 716), DN range [610, 17021]; imgs_2_rect shape (824, 716), DN range [179, 15565]; label test_labels/lasvegas/cm/cm.png shape (824, 716), values [0.0, 255.0], change px 45270 (7.67%).
- **milano** (20161228 / 20180122): imgs_1_rect shape (545, 558), DN range [0, 28000]; imgs_2_rect shape (545, 558), DN range [0, 29115]; label test_labels/milano/cm/cm.png shape (545, 558), values [0.0, 255.0], change px 2419 (0.80%).
- **montpellier** (20150812 / 20171030): imgs_1_rect shape (426, 451), DN range [145, 7565]; imgs_2_rect shape (426, 451), DN range [109, 14519]; label test_labels/montpellier/cm/cm.png shape (426, 451), values [0.0, 255.0], change px 13054 (6.79%).
- **norcia** (20150711 / 20171018): imgs_1_rect shape (241, 385), DN range [344, 6046]; imgs_2_rect shape (241, 385), DN range [257, 7084]; label test_labels/norcia/cm/cm.png shape (241, 385), values [0.0, 255.0], change px 1227 (1.32%).
- **rio** (20160424 / 20171011): imgs_1_rect shape (353, 426), DN range [0, 14635]; imgs_2_rect shape (353, 426), DN range [59, 7146]; label test_labels/rio/cm/cm.png shape (353, 426), values [0.0, 255.0], change px 8552 (5.69%).
- **saclay_w** (20160315 / 20170829): imgs_1_rect shape (639, 688), DN range [46, 27870]; imgs_2_rect shape (639, 688), DN range [1, 12277]; label test_labels/saclay_w/cm/cm.png shape (639, 688), values [0.0, 255.0], change px 5018 (1.14%).
- **valencia** (20160730 / 20171107): imgs_1_rect shape (458, 476), DN range [671, 9784]; imgs_2_rect shape (458, 476), DN range [88, 28000]; label test_labels/valencia/cm/cm.png shape (458, 476), values [0.0, 255.0], change px 969 (0.44%).

## Reproduce

```bash
python scripts/run_oscd_benchmark.py --download --data-dir /tmp/oscd_raw
python scripts/run_oscd_benchmark.py --data-dir /tmp/oscd_raw --output-dir outputs/oscd-benchmark
```
