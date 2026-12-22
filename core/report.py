"""PDF report builder (Ch.9) + matplotlib figure helpers + warnings engine.
Light theme: page #FFFFFF, headings #0B2545, accent #0B7A73, body #1E293B,
zebra #F1F5F9, grid #CBD5E1, callouts #E6F7F5/#0B7A73 and #FEF6DC/#FBBF24.
Auto wording is factual only - never causal claims."""
import io as _io
import os
import platform
import sys
from datetime import datetime, timezone

import numpy as np

PDF_COLORS = {"page": "#FFFFFF", "heading": "#0B2545", "accent": "#0B7A73",
              "body": "#1E293B", "zebra": "#F1F5F9", "grid": "#CBD5E1",
              "callout_bg": "#E6F7F5", "callout_border": "#0B7A73",
              "warn_bg": "#FEF6DC", "warn_border": "#FBBF24"}

LIMITATIONS = [
    "Classical thresholding is sensitive to the threshold; see the sensitivity note.",
    "Spectral-index rules are heuristic. NDBI confuses built-up with bare soil, especially in arid regions; MNDWI can confuse shadow with water; NDVI is affected by crop calendar.",
    "Seasonal and illumination effects are reduced by choosing same-season pairs and using surface reflectance, but not eliminated.",
    "Optical data cannot see through clouds (relevant to monsoon floods). Radar (Sentinel-1) would help and is future work.",
    "Resolution limits: at 10 m a pixel is 100 square metres; individual houses or narrow rivers are not resolved. At 30 m (Landsat) even more so.",
    "No causal interpretation: the system detects spectral change, not the reason for it.",
    "OSCD ground truth covers only urban change, so vegetation and water modules are validated qualitatively, plus against documented events.",
    "Registration accuracy for non-georeferenced images depends on image texture; featureless scenes (desert, water, snow) can fail.",
    "Single date pair only: no time-series trend analysis.",
]

def compute_warnings(meta):
    """meta keys (all optional): masked_percent, rmse, rmse_target, sensor_t1, sensor_t2,
    date_t1, date_t2 (date objects), rgb_only, overlap_percent."""
    warnings = []
    mp = meta.get("masked_percent")
    warn_at = meta.get("masked_warning", 30)
    if mp is not None and mp > warn_at:
        warnings.append(f"{mp:.1f}% of pixels were masked (cloud/shadow/snow/nodata), above the {warn_at:g}% warning level; results cover only the valid area.")
    rmse, target = meta.get("rmse"), meta.get("rmse_target", 1.5)
    if rmse is not None and target is not None and rmse > target:
        warnings.append(f"Registration RMSE {rmse:.2f} px exceeds the {target} px target; edges may show false change.")
    s1, s2 = meta.get("sensor_t1"), meta.get("sensor_t2")
    if s1 and s2 and s1 != s2:
        warnings.append(f"Sensors differ between dates ({s1} vs {s2}); band widths differ, so differences must be interpreted with care.")
    d1, d2 = meta.get("date_t1"), meta.get("date_t2")
    if d1 is not None and d2 is not None:
        try:
            mdiff = abs(d1.month - d2.month); mdiff = min(mdiff, 12 - mdiff)
            if mdiff > 2:
                warnings.append(f"Acquisition months differ by {mdiff} months; seasonal/phenological change may be mistaken for land-cover change.")
        except Exception:
            pass
    if meta.get("rgb_only"):
        warnings.append("RGB-only input: vegetation is approximate (ExG/VARI), and urban/water spectral analyses are disabled. Values are not physical reflectance.")
    ov = meta.get("overlap_percent")
    if ov is not None and ov < 100:
        warnings.append(f"Geographic overlap of the two scenes is {ov:.1f}% of the smaller scene.")
    return warnings

def exec_summary_sentences(stats, class_rows, date_t1="", date_t2=""):
    """3-5 factual sentences from measured numbers only. No causal claims."""
    pct = stats.get("percent_change")
    pct_txt = "not defined (no valid pixels)" if pct is None else f"{pct:.2f}%"
    sentences = [
        f"Between {date_t1 or 'T1'} and {date_t2 or 'T2'}, {stats.get('changed_pixels', 0):,} of "
        f"{stats.get('valid_pixels', 0):,} valid pixels were flagged as changed ({pct_txt}, "
        f"{stats.get('changed_area_ha', 0):.2f} ha).",
    ]
    nonzero = [r for r in (class_rows or []) if r[1] > 0]
    if nonzero:
        top = max(nonzero, key=lambda r: r[1])
        sentences.append(f"The largest classified change was {top[0].lower()} "
                         f"({top[1]:,} pixels, {top[2]:.2f} ha).")
        names = ", ".join(f"{r[0].lower()} {r[2]:.2f} ha" for r in nonzero)
        sentences.append(f"Classified areas were: {names}.")
    else:
        sentences.append("No pixels matched the vegetation, urban or water class rules.")
    sentences.append("These figures describe spectral change between the two dates; "
                     "they do not by themselves establish the cause of any change.")
    return sentences[:5]

def _fig_png(fig, dpi=200):
    buf = _io.BytesIO()
    fig.savefig(buf, format="png", dpi=dpi, bbox_inches="tight", facecolor="white")
    import matplotlib.pyplot as plt
    plt.close(fig)
    return buf.getvalue()

def figure_image(rgb8, title=""):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(5, 5))
    ax.imshow(rgb8); ax.set_title(title, fontsize=10); ax.set_xticks([]); ax.set_yticks([])
    return _fig_png(fig)

def figure_index(arr, title="", cmap="RdYlGn", vmin=-1, vmax=1, label=""):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(5, 5))
    im = ax.imshow(np.ma.masked_invalid(np.asarray(arr, "float32")), cmap=cmap, vmin=vmin, vmax=vmax)
    ax.set_title(title, fontsize=10); ax.set_xticks([]); ax.set_yticks([])
    fig.colorbar(im, ax=ax, shrink=0.85, label=label)
    return _fig_png(fig)

def figure_histogram(values, threshold=None, title="Change magnitude", xlabel="Magnitude"):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    v = np.asarray(values, "float32"); v = v[np.isfinite(v)]
    fig, ax = plt.subplots(figsize=(6, 3.6))
    if v.size:
        ax.hist(v, bins=80, color="#0B7A73", edgecolor="none")
    if threshold is not None:
        ax.axvline(threshold, color="#D55E00", linewidth=2, label=f"threshold t = {threshold:.4f}")
        ax.legend(fontsize=8)
    ax.set_title(title, fontsize=10); ax.set_xlabel(xlabel); ax.set_ylabel("Pixels")
    ax.grid(alpha=0.3)
    return _fig_png(fig)

def figure_class_map(cls, base_rgb8=None, opacity=0.7, title="Change map"):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch
    from .classify import CLASS_COLORS, CLASS_NAMES, overlay_classes, class_map_rgb
    img = overlay_classes(base_rgb8, cls, opacity) if base_rgb8 is not None else class_map_rgb(cls)
    fig, ax = plt.subplots(figsize=(5.6, 5))
    ax.imshow(img); ax.set_title(title, fontsize=10); ax.set_xticks([]); ax.set_yticks([])
    handles = [Patch(color=CLASS_COLORS[k], label=CLASS_NAMES[k])
               for k in sorted(CLASS_COLORS) if (np.asarray(cls) == k).any()]
    if handles:
        ax.legend(handles=handles, fontsize=7, loc="upper left", bbox_to_anchor=(1.01, 1.0))
    return _fig_png(fig)

def figure_index_panels(idx1, idx2, title="", cmap="RdYlGn", vmin=-1, vmax=1, label=""):
    """T1 | T2 | change (T2-T1) panels on one shared scale (Ch.9 pp.9-11)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    diff = np.asarray(idx2, "float32") - np.asarray(idx1, "float32")
    fig, axes = plt.subplots(1, 3, figsize=(9, 3.2))
    im = None
    for ax, arr, sub in zip(axes, (idx1, idx2, diff),
                            (f"{title} T1", f"{title} T2", "Change (T2-T1)")):
        im = ax.imshow(np.ma.masked_invalid(np.asarray(arr, "float32")),
                       cmap=cmap, vmin=vmin, vmax=vmax)
        ax.set_title(sub, fontsize=9); ax.set_xticks([]); ax.set_yticks([])
    fig.colorbar(im, ax=axes, shrink=0.85, label=label)
    return _fig_png(fig)

def figure_bar(labels, values_ha, colors, title=""):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(6, 3.4))
    ax.bar(labels, values_ha, color=colors)
    ax.set_ylabel("Area (ha)"); ax.set_title(title, fontsize=10); ax.grid(axis="y", alpha=0.3)
    for i, v in enumerate(values_ha):
        ax.text(i, v, f"{v:.2f}", ha="center", va="bottom", fontsize=8)
    return _fig_png(fig)

def software_versions():
    versions = {"python": sys.version.split()[0], "platform": platform.platform()}
    for mod in ("numpy", "scipy", "cv2", "skimage", "rasterio", "matplotlib",
                "plotly", "PIL", "reportlab", "streamlit", "pandas"):
        try:
            m = __import__(mod)
            versions[mod] = getattr(m, "__version__", "unknown")
        except Exception:
            versions[mod] = "not installed"
    return versions

def build_report(path, meta, stats=None, class_rows=None, figures=None,
                 sections=None, parameters=None, warnings=None, evaluation=None,
                 input_rows=None, masked_rows=None, registration=None,
                 analysis_rows=None):
    """Build the Ch.9 PDF. figures: dict key -> PNG bytes. Returns path.
    All numbers come from the caller (measured); nothing is invented here."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import (BaseDocTemplate, PageTemplate, Frame, Paragraph,
                                    Spacer, Table, TableStyle, Image, PageBreak,
                                    KeepTogether)
    meta = meta or {}; stats = stats or {}; class_rows = class_rows or []
    figures = figures or {}; parameters = parameters or {}
    warnings = warnings if warnings is not None else compute_warnings(meta)
    title = meta.get("title") or "Satellite Image Change Detection System"
    heading = colors.HexColor(PDF_COLORS["heading"]); accent = colors.HexColor(PDF_COLORS["accent"])
    body_c = colors.HexColor(PDF_COLORS["body"]); zebra = colors.HexColor(PDF_COLORS["zebra"])
    grid = colors.HexColor(PDF_COLORS["grid"])

    def on_page(canvas, doc):
        canvas.saveState()
        canvas.setFillColor(colors.white); canvas.rect(0, 0, A4[0], A4[1], fill=1, stroke=0)
        canvas.setFillColor(heading); canvas.setFont("Helvetica-Bold", 9)
        canvas.drawString(18*mm, A4[1]-12*mm, title[:80])
        canvas.setStrokeColor(accent); canvas.setLineWidth(1.2)
        canvas.line(18*mm, A4[1]-14*mm, A4[0]-18*mm, A4[1]-14*mm)
        canvas.setFillColor(body_c); canvas.setFont("Helvetica", 8)
        canvas.drawString(18*mm, 12*mm, "Satellite Image Change Detection System")
        canvas.drawRightString(A4[0]-18*mm, 12*mm, f"Page {doc.page}")
        canvas.restoreState()

    doc = BaseDocTemplate(path, pagesize=A4, leftMargin=18*mm, rightMargin=18*mm,
                          topMargin=18*mm, bottomMargin=16*mm,
                          title=title, author=meta.get("author", ""))
    frame = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="main")
    doc.addPageTemplates([PageTemplate(id="page", frames=[frame], onPage=on_page)])
    ss = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=ss["Heading1"], textColor=heading, fontSize=16, spaceBefore=14, spaceAfter=6)
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], textColor=heading, fontSize=12.5, spaceBefore=10, spaceAfter=4)
    body = ParagraphStyle("body", parent=ss["BodyText"], textColor=body_c, fontSize=10, leading=14)
    caption = ParagraphStyle("cap", parent=body, fontSize=8.5, alignment=1, spaceBefore=3, spaceAfter=8)
    cover_t = ParagraphStyle("cover", parent=h1, fontSize=24, leading=29, alignment=1)
    centre = ParagraphStyle("centre", parent=body, alignment=1, fontSize=11, leading=16)
    story, fig_no = [], [0]

    def P(text, style=body):
        story.append(Paragraph(str(text), style))
    def H(text):
        story.append(Paragraph(str(text), h1))
    def H2(text):
        story.append(Paragraph(str(text), h2))
    def fig(key, caption_text, width_mm=120):
        if key in figures and figures[key]:
            fig_no[0] += 1
            img = Image(_io.BytesIO(figures[key]))
            ratio = img.imageHeight / max(img.imageWidth, 1)
            img.drawWidth = width_mm*mm; img.drawHeight = width_mm*mm*ratio
            img.hAlign = "CENTER"
            story.append(KeepTogether([img, Paragraph(
                f"Figure {fig_no[0]}. {caption_text}", caption)]))
    def table(rows, col_widths=None):
        t = Table([[Paragraph(str(c), body) for c in row] for row in rows],
                  colWidths=col_widths, repeatRows=1, hAlign="CENTER")
        style = [("BACKGROUND", (0, 0), (-1, 0), accent),
                 ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                 ("GRID", (0, 0), (-1, -1), 0.5, grid),
                 ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                 ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]
        for i in range(1, len(rows)):
            if i % 2 == 0:
                style.append(("BACKGROUND", (0, i), (-1, i), zebra))
        t.setStyle(TableStyle(style)); story.append(t); story.append(Spacer(1, 4*mm))
    def callout(text, warn=False):
        bg = colors.HexColor(PDF_COLORS["warn_bg"] if warn else PDF_COLORS["callout_bg"])
        bd = colors.HexColor(PDF_COLORS["warn_border"] if warn else PDF_COLORS["callout_border"])
        t = Table([[Paragraph(str(text), body)]], colWidths=[doc.width])
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), bg),
                               ("BOX", (0, 0), (-1, -1), 1, bd),
                               ("LEFTPADDING", (0, 0), (-1, -1), 8),
                               ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                               ("TOPPADDING", (0, 0), (-1, -1), 6),
                               ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
        story.append(t); story.append(Spacer(1, 3*mm))
    def wanted(name):
        return sections is None or name in sections

    # Cover
    if wanted("Cover"):
        story.append(Spacer(1, 35*mm))
        if meta.get("logo_path") and os.path.exists(str(meta["logo_path"])):
            logo = Image(str(meta["logo_path"])); logo.drawWidth = 35*mm
            logo.drawHeight = 35*mm * logo.imageHeight / max(logo.imageWidth, 1)
            logo.hAlign = "CENTER"; story.append(logo); story.append(Spacer(1, 8*mm))
        P(title, cover_t); story.append(Spacer(1, 6*mm))
        for label, key in (("Author", "author"), ("Institution", "institution"),
                           ("Supervisor", "supervisor"), ("Study area", "study_area"),
                           ("Version", "version")):
            if meta.get(key):
                P(f"{label}: {meta[key]}", centre)
        P(f"Dates compared: {meta.get('date_t1','T1')} to {meta.get('date_t2','T2')}", centre)
        P(f"Generated (UTC): {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M')}", centre)
        story.append(PageBreak())

    if wanted("Executive summary"):
        H("Executive summary")
        pct = stats.get("percent_change")
        table([["Valid pixels", "Changed pixels", "Changed (%)", "Changed area (ha)"],
               [f"{stats.get('valid_pixels',0):,}", f"{stats.get('changed_pixels',0):,}",
                "not defined" if pct is None else f"{pct:.2f}",
                f"{stats.get('changed_area_ha',0):.2f}"]])
        for s in exec_summary_sentences(stats, class_rows, meta.get("date_t1",""), meta.get("date_t2","")):
            P(s)
    if wanted("Input data"):
        H("Input data")
        rows = input_rows or [["Field", "T1", "T2"],
                              ["Sensor", meta.get("sensor_t1",""), meta.get("sensor_t2","")],
                              ["Date", meta.get("date_t1",""), meta.get("date_t2","")]]
        table(rows)
        callout("Contains modified Copernicus Sentinel data (Sentinel-2). "
                "Landsat data courtesy of the U.S. Geological Survey. "
                "OSCD: Daudt, Le Saux and Boulch (2018).")
    if wanted("Method and parameters"):
        H("Method and parameters")
        P("Surface reflectance was computed per sensor, invalid pixels (nodata/cloud/shadow/snow) "
          "were masked on both dates, T2 was aligned to the T1 grid, change magnitude was computed "
          "by change vector analysis (CVA) or the selected alternative, thresholded, cleaned "
          "morphologically, and classified with NDVI/NDBI/MNDWI rules (vegetation, then urban, "
          "then water priority). Enhancement (stretch/CLAHE) was used for display only and never "
          "fed into change detection.")
        P("Formulas: NDVI=(NIR-Red)/(NIR+Red); NDWI=(Green-NIR)/(Green+NIR); "
          "MNDWI=(Green-SWIR1)/(Green+SWIR1); NDBI=(SWIR1-NIR)/(SWIR1+NIR). "
          "Sentinel-2 reflectance=(DN+BOA offset)/10000; Landsat reflectance=DN x 0.0000275 - 0.2.")
        if parameters:
            table([["Parameter", "Value"]] + [[k, v] for k, v in parameters.items()])
    if wanted("Preprocessing and registration"):
        H("Preprocessing and registration")
        if masked_rows:
            table(masked_rows)
        if registration:
            table([["Registration", "Value"]] + [[k, v] for k, v in registration.items()])
        fig("checkerboard", f"Checkerboard alignment check, {meta.get('date_t1','T1')} / {meta.get('date_t2','T2')}.")
        fig("histograms", "Per-band histograms before/after preprocessing.")
    if wanted("Images T1 and T2"):
        H("Images T1 and T2")
        fig("t1", f"True-colour image T1 ({meta.get('date_t1','')}).")
        fig("t2", f"True-colour image T2 ({meta.get('date_t2','')}).")
    if wanted("Change detection"):
        H("Change detection")
        fig("magnitude", "Change magnitude (CVA Euclidean length).")
        fig("magnitude_histogram", "Magnitude histogram with the applied threshold marked.")
        fig("binary", "Binary change mask after morphological cleaning.")
    if wanted("Change map"):
        H("Change map")
        fig("change_map", "Classified change map overlaid on T2 (Okabe-Ito class colours, legend included).", 140)
        if class_rows:
            table([["Class", "Pixels", "Area (ha)", "% of valid"]] +
                  [[r[0], f"{r[1]:,}", f"{r[2]:.2f}", "not defined" if r[3] is None else f"{r[3]:.2f}"]
                   for r in class_rows])
    for name, key in (("Vegetation analysis", "vegetation"), ("Urban analysis", "urban"),
                      ("Water analysis", "water")):
        if wanted(name):
            H(name)
            fig(key, f"{name} panels (shared scale, {meta.get('date_t1','T1')} / {meta.get('date_t2','T2')}).", 140)
            fig(key + "_histogram", f"{name} change histogram with threshold marked.")
            fig(key + "_bar", f"{name} gain/loss areas.")
            if analysis_rows and analysis_rows.get(key):
                table(analysis_rows[key])
    if wanted("Statistics"):
        H("Statistics")
        table([["Measure", "Value"],
               ["Valid pixels", f"{stats.get('valid_pixels',0):,}"],
               ["Changed pixels", f"{stats.get('changed_pixels',0):,}"],
               ["Percent changed", "not defined" if stats.get("percent_change") is None else f"{stats['percent_change']:.2f}%"],
               ["Changed area (ha)", f"{stats.get('changed_area_ha',0):.2f}"],
               ["Changed area (km2)", f"{stats.get('changed_area_km2',0):.4f}"]])
        if class_rows:
            table([["Class", "Pixels", "Area (ha)", "% of valid"]] +
                  [[r[0], f"{r[1]:,}", f"{r[2]:.2f}", "not defined" if r[3] is None else f"{r[3]:.2f}"]
                   for r in class_rows])
        fig("grid_heatmap", "4x4 grid: percent changed per cell.")
        if evaluation:
            H2("Evaluation against ground truth")
            table([["TP", "FP", "FN", "TN", "Precision", "Recall", "F1", "IoU", "OA", "Kappa"],
                   [evaluation.get("tp",""), evaluation.get("fp",""), evaluation.get("fn",""),
                    evaluation.get("tn","")] +
                   [f"{evaluation.get(k,0):.4f}" for k in ("precision","recall","f1","iou","oa","kappa")]])
            callout("Overall Accuracy is misleading when change is rare (a map that predicts "
                    "'no change' everywhere can score high OA); F1 and IoU are the headline metrics.", warn=True)
    if wanted("Interpretation and limitations"):
        H("Interpretation and limitations")
        P("The maps show where the spectrum changed between the two dates and which class rule "
          "fired. They do not establish why the change happened; field knowledge or documented "
          "events are needed for causal interpretation.")
        for w in warnings:
            callout(w, warn=True)
        H2("Known limitations")
        for lim in LIMITATIONS:
            P(f"- {lim}")
    if wanted("Reproducibility"):
        H("Reproducibility")
        rows = [["Item", "Value"],
                ["Generated (UTC)", datetime.now(timezone.utc).isoformat(timespec="seconds")],
                ["Sensor T1 / T2", f"{meta.get('sensor_t1','')} / {meta.get('sensor_t2','')}"],
                ["Dates", f"{meta.get('date_t1','')} to {meta.get('date_t2','')}"],
                ["SHA-256 T1 (first 12)", str(meta.get("sha256_t1",""))[:12]],
                ["SHA-256 T2 (first 12)", str(meta.get("sha256_t2",""))[:12]]]
        rows += [[f"Software: {k}", v] for k, v in software_versions().items()]
        rows += [[f"Parameter: {k}", v] for k, v in parameters.items()]
        table(rows)
    doc.build(story)
    return path
