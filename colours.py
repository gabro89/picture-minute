"""Restoring faded colours, removing noise, and colourising black-and-white photos."""

from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

import config
from cropping import downscale


def is_monochrome(bgr: np.ndarray) -> bool:
    lab = cv2.cvtColor(downscale(bgr, 400)[0], cv2.COLOR_BGR2LAB).astype(np.float32)
    a, b = lab[..., 1] - 128, lab[..., 2] - 128
    # sepia/B&W: chroma is low and nearly constant in direction (one tint everywhere)
    return float(np.std(a) + np.std(b)) < 7.0


def stretch_channels(bgr: np.ndarray, low: float = 0.5, high: float = 99.5) -> np.ndarray:
    out = np.empty_like(bgr, dtype=np.float32)
    sample = downscale(bgr, 800)[0]
    for c in range(3):
        lo, hi = np.percentile(sample[..., c], (low, high))
        out[..., c] = (bgr[..., c].astype(np.float32) - lo) * 255.0 / max(hi - lo, 1)
    return np.clip(out, 0, 255).astype(np.uint8)


def neutralise_cast(bgr: np.ndarray, strength: float = 0.6) -> np.ndarray:
    """Pull the median colour toward neutral grey — removes the red/magenta cast of
    faded colour prints. Not all the way, so a warm scene stays a little warm."""
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
    sample = cv2.cvtColor(downscale(bgr, 600)[0], cv2.COLOR_BGR2LAB).astype(np.float32)
    for c in (1, 2):
        shift = (np.median(sample[..., c]) - 128) * strength
        lab[..., c] = np.clip(lab[..., c] - shift, 0, 255)
    return cv2.cvtColor(lab.astype(np.uint8), cv2.COLOR_LAB2BGR)


def local_contrast(bgr: np.ndarray, clip: float = 1.3, strength: float = 0.5) -> np.ndarray:
    """Gentle CLAHE on lightness, blended with the original so it never looks 'HDR'."""
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)
    clahe = cv2.createCLAHE(clipLimit=clip, tileGridSize=(6, 6))
    lightness = lab[..., 0]
    lab[..., 0] = cv2.addWeighted(clahe.apply(lightness), strength, lightness, 1 - strength, 0)
    return cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)


def boost_saturation(bgr: np.ndarray, factor: float = 1.08) -> np.ndarray:
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV).astype(np.float32)
    hsv[..., 1] = np.clip(hsv[..., 1] * factor, 0, 255)
    return cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR)


def restore_colours(bgr: np.ndarray, mono: bool) -> np.ndarray:
    if mono:
        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        lo, hi = np.percentile(gray, (0.5, 99.5))
        gray = np.clip((gray.astype(np.float32) - lo) * 255.0 / max(hi - lo, 1), 0, 255)
        out = cv2.cvtColor(gray.astype(np.uint8), cv2.COLOR_GRAY2BGR)
        return local_contrast(out, strength=0.6)
    out = stretch_channels(bgr)
    out = neutralise_cast(out)
    out = local_contrast(out)
    return boost_saturation(out)


def denoise_and_sharpen(bgr: np.ndarray) -> np.ndarray:
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)
    light = lab[..., 0].copy()
    clean = cv2.fastNlMeansDenoising(light, None, h=4, templateWindowSize=7, searchWindowSize=15)
    sharp = cv2.addWeighted(clean, 1.3, cv2.GaussianBlur(clean, (0, 0), 1.6), -0.3, 0)
    # half of the grain comes back, unsharpened: without it skin looks painted, in flat patches
    lab[..., 0] = np.rint(np.clip(sharp + 0.5 * (light.astype(np.float32) - clean), 0, 255))
    lab[..., 1] = cv2.GaussianBlur(lab[..., 1], (0, 0), 1.5)  # kill colour speckle
    lab[..., 2] = cv2.GaussianBlur(lab[..., 2], (0, 0), 1.5)
    return cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)


def adjust_tone(bgr: np.ndarray, brightness: int, warmth: int, contrast: int) -> np.ndarray:
    """The user's sliders, each -100..100. The curves keep black and white in place, so no detail is
    cut off. The preview in ui/app.js (toneCurves) draws the same ones: change them together."""
    x = np.linspace(0, 1, 256)
    curves = []
    for tint in (1, 0, -1):  # blue, green, red
        y = x ** 2 ** ((0.35 * tint * warmth - brightness) / 100)
        curves.append(y + 0.007 * contrast * (y * y * (3 - 2 * y) - y))
    return cv2.LUT(bgr, np.rint(np.stack(curves, axis=1)[:, None] * 255).astype(np.uint8))


@lru_cache(maxsize=1)
def colour_net(path: Path):
    if not path.exists():
        raise RuntimeError("the colourising model is not installed yet: download it in Settings")
    return cv2.dnn.readNetFromONNX(np.fromfile(path, np.uint8))  # OpenCV can't open accented paths


def colourise(gray_bgr: np.ndarray) -> np.ndarray:
    """Add colours guessed by DDColor to a grey image. Only the a/b colour channels come from
    the model; the lightness, and with it every detail and face, is the photo's own."""
    h, w = gray_bgr.shape[:2]
    small = cv2.resize(gray_bgr, (512, 512), interpolation=cv2.INTER_AREA)
    model_id = config.colour_model_id()
    net = colour_net(config.model_path(model_id))
    net.setInput(cv2.dnn.blobFromImage(small, 1 / 255))
    ab = net.forward()[0].transpose(1, 2, 0) * config.COLOUR_MODELS[model_id]["strength"]
    lab = cv2.cvtColor(gray_bgr.astype(np.float32) / 255, cv2.COLOR_BGR2LAB)
    lab[..., 1:] = cv2.resize(ab, (w, h), interpolation=cv2.INTER_LINEAR)
    return np.rint(cv2.cvtColor(lab, cv2.COLOR_LAB2BGR).clip(0, 1) * 255).astype(np.uint8)
