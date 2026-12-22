"""Evaluation against ground truth (Ch.10). Never report OA alone."""
import numpy as np

def confusion_counts(pred, truth, valid=None):
    pred = np.asarray(pred, bool); truth = np.asarray(truth, bool)
    if valid is None:
        valid = np.ones_like(truth, bool)
    valid = np.asarray(valid, bool)
    p, t = pred[valid], truth[valid]
    return {"tp": int((p & t).sum()), "fp": int((p & ~t).sum()),
            "fn": int((~p & t).sum()), "tn": int((~p & ~t).sum())}

def metrics_from_counts(tp, fp, fn, tn):
    n = tp + fp + fn + tn
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    iou = tp / (tp + fp + fn) if tp + fp + fn else 0.0
    oa = (tp + tn) / n if n else 0.0
    pe = ((tp + fp) * (tp + fn) + (fn + tn) * (fp + tn)) / (n * n) if n else 0.0
    kappa = (oa - pe) / (1 - pe) if pe != 1 else 0.0
    return dict(precision=prec, recall=rec, f1=f1, iou=iou, oa=oa, kappa=kappa,
                tp=int(tp), fp=int(fp), fn=int(fn), tn=int(tn))

def evaluate(pred, truth, valid=None):
    c = confusion_counts(pred, truth, valid)
    return metrics_from_counts(c["tp"], c["fp"], c["fn"], c["tn"])

def micro_macro(per_pair_counts):
    """Micro-average: sum TP/FP/FN/TN first, then metrics. Macro: mean per-pair F1."""
    tot = {k: sum(c[k] for c in per_pair_counts) for k in ("tp", "fp", "fn", "tn")}
    micro = metrics_from_counts(**tot)
    f1s = [metrics_from_counts(**c)["f1"] for c in per_pair_counts]
    return {"micro": micro, "macro_f1": float(np.mean(f1s)) if f1s else 0.0,
            "totals": tot}
