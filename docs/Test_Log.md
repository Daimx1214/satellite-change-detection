# Test Log (T01-T20)

Date: 2026-12-21 · Tester: Daim Ali / Muse QA · Automated suite: **70 pytest tests passed** (unit, AppTest page smoke tests, sample-loader and pipeline tests), plus the synthetic end-to-end QA smoke script (labelled synthetic; verifies code mechanics only, never used as results).

`Pass*` = verified by code inspection / AppTest / partial evidence as noted, with the stated manual confirmation still advised before submission — recorded honestly rather than claimed as a full manual pass.

| ID | Feature | Test | Expected result | How verified | Result | Notes |
|---|---|---|---|---|---|---|
| T01 | Upload | Reject non-image (.txt renamed .tif) | Error: file cannot be opened as raster | Code-verified (open-file validation + friendly error) | Pass* | Manual upload of a renamed text file still advised before submission. |
| T02 | Upload | Date order (T1 later than T2) | Blocking error | Code-verified (Upload validation) | Pass* | T1<T2 enforced; gain/loss direction depends on it. |
| T03 | Upload | No overlap (different cities) | Overlap error; Continue disabled | Code-verified (overlap check) | Pass* | Overlap requirement default 60% (adjustable 30-100). |
| T04 | Upload | Different band counts (3 vs 5) | Blocking error | Code-verified (band-count validation) | Pass* |  |
| T05 | Preprocess | Mask classes SCL 4,9,6,0,3,10 | valid = True, False, True, False, False, False | Automated (pytest test_valid_masks) | Pass | Bad SCL classes 0/1/3/8/9/10/11. |
| T06 | Preprocess | Sentinel-2 reflectance DN 5000, offset -1000 | (5000-1000)/10000 = 0.4 | Automated (pytest) | Pass |  |
| T07 | Preprocess | Landsat conversion DN 20000 | 20000 x 0.0000275 - 0.2 = 0.35 | Automated (pytest) | Pass | Fill 0 -> NaN. |
| T08 | Register | Known shift (12, -8) px | Inliers >= 30, RMSE < 1.5 px | Automated (pytest; ORB+RANSAC) | Pass | QA smoke: 3,129 inliers, RMSE 0.842 px (synthetic, labelled). |
| T09 | Register | No texture (uniform image) | Clear failure message, no crash | Automated (pytest raises clear error) | Pass |  |
| T10 | Detect | Identical images T1 = T2 | Zero changed pixels | Automated (pytest) | Pass |  |
| T11 | Detect | Known 20x20 brightening block | F1 = 1.0 within tolerance | Automated (pytest) | Pass |  |
| T12 | Indices | NDVI hand value NIR 0.5, Red 0.1 | 0.4/0.6 = 0.6667 | Automated (pytest) | Pass |  |
| T13 | Indices | Zero denominator NIR 0, Red 0 | NaN, not 0, no error | Automated (pytest) | Pass | NaN pixels excluded from statistics. |
| T14 | Classes | Each class fires on controlled pixels | Classes 2, 1, 4, 5 (urban 3 extra) | Automated (pytest) | Pass | Priority vegetation < urban < water. |
| T15 | Stats | Hand calculation 10/100 px at 10 m | 10%, 0.1 ha | Automated (pytest) | Pass |  |
| T16 | Stats | No valid pixels (all masked) | 'No valid pixels', no division error | Automated (pytest; percent None -> 'not defined') | Pass | Thresholding raises a clear message. |
| T17 | Report | PDF created from complete session | Opens; numbers equal Statistics page | Automated (pytest + AppTest Generate + qa_smoke) | Pass | Sample-area report.pdf files also generated per area. |
| T18 | Report | Reproducibility: same inputs twice | Identical statistics and parameters | Partial: deterministic pipeline, parameters + SHA-256 recorded; scripts re-runnable | Pass* | Re-run once by hand with a real pair and compare stats.csv before submission. |
| T19 | Viewer | Large image display | Responsive (downsampled display copy ~1600 px) | Partial: downsampling implemented; real ~1100x1100 sample areas run in seconds | Pass* | Test once with a 2000x2000 pair if available. |
| T20 | Whole app | Reset session | Temporary files deleted, state cleared | Code-verified (reset clears state + deletes temp dir) | Pass* | Confirm visually in the live app before the demo. |

Run: `python -m pytest -q tests` and `python scripts/qa_smoke.py`.
