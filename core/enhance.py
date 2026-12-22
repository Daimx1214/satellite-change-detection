"""Display-only enhancement. NEVER feed results into change detection (golden rule)."""
import numpy as np
import cv2
from .registration import to_uint8

def clahe_rgb(rgb8, clip=2.0, tiles=8):
    lab = cv2.cvtColor(np.asarray(rgb8, "uint8"), cv2.COLOR_RGB2LAB)
    lab[..., 0] = cv2.createCLAHE(clipLimit=float(clip),
                                  tileGridSize=(int(tiles), int(tiles))).apply(lab[..., 0])
    return cv2.cvtColor(lab, cv2.COLOR_LAB2RGB)

def gamma_correct(rgb8, gamma=1.0):
    if gamma == 1.0:
        return np.asarray(rgb8, "uint8").copy()
    lut = np.clip((np.arange(256) / 255.0) ** (1.0 / float(gamma)) * 255, 0, 255).astype("uint8")
    return cv2.LUT(np.asarray(rgb8, "uint8"), lut)

def brightness_contrast(rgb8, brightness=0, contrast=1.0):
    return np.clip(np.asarray(rgb8, "float32") * float(contrast) + float(brightness),
                   0, 255).astype("uint8")

def unsharp(rgb8, radius=1.0, amount=0.5):
    img = np.asarray(rgb8, "uint8")
    blur = cv2.GaussianBlur(img, (0, 0), float(radius))
    return np.clip(img.astype("float32") + float(amount) * (img.astype("float32") - blur),
                   0, 255).astype("uint8")

def white_balance(rgb8):
    """Grey-world white balance."""
    img = np.asarray(rgb8, "float32")
    means = img.reshape(-1, img.shape[-1]).mean(axis=0)
    grey = means.mean()
    gains = np.where(means > 1e-6, grey / np.maximum(means, 1e-6), 1.0)
    return np.clip(img * gains, 0, 255).astype("uint8")

def composite(bands, kind="true-colour", p_low=2, p_high=98):
    """bands: dict name->float array. Returns HxWx3 uint8.
    true-colour (R,G,B); colour-infrared (NIR,R,G); SWIR (SWIR1,NIR,R)."""
    order = {"true-colour": ("red", "green", "blue"),
             "colour-infrared": ("nir", "red", "green"),
             "swir": ("swir1", "nir", "red")}.get(kind, ("red", "green", "blue"))
    chans = []
    shape = None
    for name in order:
        if name in bands:
            chans.append(to_uint8(bands[name], p_low, p_high)); shape = chans[-1].shape
        else:
            chans.append(None)
    if shape is None:
        raise ValueError("No bands available for composite")
    chans = [c if c is not None else np.zeros(shape, "uint8") for c in chans]
    return np.dstack(chans)

def enhance_rgb(rgb8, gamma=1.0, brightness=0, contrast=1.0, clahe=False,
                clahe_clip=2.0, clahe_tiles=8, unsharp_on=False, unsharp_radius=1.0,
                unsharp_amount=0.5, white_balance_on=False):
    out = np.asarray(rgb8, "uint8")
    if white_balance_on:
        out = white_balance(out)
    out = brightness_contrast(out, brightness, contrast)
    out = gamma_correct(out, gamma)
    if clahe:
        out = clahe_rgb(out, clahe_clip, clahe_tiles)
    if unsharp_on:
        out = unsharp(out, unsharp_radius, unsharp_amount)
    return out

def downsample_display(img, max_side=1600):
    """Area-averaging downsample for display only (Ch.6.3)."""
    h, w = img.shape[:2]
    scale = min(1.0, max_side / max(h, w))
    if scale >= 1.0:
        return img
    return cv2.resize(img, (max(1, int(w*scale)), max(1, int(h*scale))),
                      interpolation=cv2.INTER_AREA)
