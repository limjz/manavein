"""Photo quality gate before any upload (PLAN step 3, appendix A.1). Thresholds are starting values to calibrate."""

import cv2
import numpy as np
from skimage.filters import frangi

MIN_ARM_FRACTION = 0.08  # a whole forearm (elbow to fist) covers ~10-20% of a 4:3 photo; 0.20 rejected good shots
MIN_SHARPNESS = 15.0  # Laplacian variance inside the arm at 900 px; calibrate on real photos
MAX_CLIPPED = 0.08
MIN_VEIN_SIGNAL = 25.0  # PLAN Q4
MAX_SKIN_BORDER_SIDES = 2

NO_VEINS = 'No visible veins. Tighten the tourniquet, make a fist, retake with light from above, or palpate.'


def _crop900(bgr, mask):
    ys, xs = np.where(mask)
    bgr, mask = bgr[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1], mask[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1]
    f = 900 / max(bgr.shape[:2])
    bgr = cv2.resize(bgr, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
    mask = cv2.resize(mask.astype(np.uint8), (bgr.shape[1], bgr.shape[0]), interpolation=cv2.INTER_NEAREST).astype(bool)
    return bgr, mask


def vein_signal(bgr, sk):
    """PLAN appendix A.1, unchanged. bgr: arm crop with long side 900; sk: arm mask."""
    G = (np.clip(bgr[:, :, 1] / 255, 1 / 255, 1)) ** 2.2
    g = cv2.GaussianBlur(G, (0, 0), 1.5)
    g[~sk] = np.median(g[sk])
    F = -(g - cv2.GaussianBlur(g, (0, 0), 20))
    z = cv2.GaussianBlur(F * 1000, (0, 0), 2.0)
    dt = cv2.distanceTransform(sk.astype(np.uint8), cv2.DIST_L2, 5)
    zone = dt > 0.30 * dt.max()
    return float(np.percentile(frangi(z, sigmas=[3, 5, 7], black_ridges=False)[zone], 99) * 1e3)


def _skin_border_sides(bgr, mask):
    ycc = cv2.cvtColor(bgr, cv2.COLOR_BGR2YCrCb).astype(int)
    cr, cb = np.median(ycc[..., 1][mask]), np.median(ycc[..., 2][mask])
    skin = (np.abs(ycc[..., 1] - cr) < 14) & (np.abs(ycc[..., 2] - cb) < 14)
    return sum(edge.mean() > 0.25 for edge in (skin[0], skin[-1], skin[:, 0], skin[:, -1]))


def check(bgr: np.ndarray, mask: np.ndarray) -> dict:
    """bgr: the photo; mask: arm mask in the same coordinates (from cutout_array)."""
    b9, m9 = _crop900(bgr, mask)
    gray = cv2.cvtColor(b9, cv2.COLOR_BGR2GRAY)
    inner = cv2.erode(m9.astype(np.uint8), np.ones((15, 15), np.uint8)).astype(bool)
    scores = {
        'arm_fraction': round(float(mask.mean()), 3),
        'sharpness': round(float(cv2.Laplacian(gray, cv2.CV_64F)[inner].var()), 1),
        'clipped': round(float(((gray <= 5) | (gray >= 250))[m9].mean()), 3),
        'vein_signal': round(vein_signal(b9, m9), 1),
        'border_sides': int(_skin_border_sides(bgr, mask)),
    }
    reasons = []
    if scores['arm_fraction'] < MIN_ARM_FRACTION:
        reasons.append('Move closer')
    if scores['sharpness'] < MIN_SHARPNESS:
        reasons.append('Hold still')
    if scores['clipped'] > MAX_CLIPPED:
        reasons.append('Too bright / too dark')
    if scores['border_sides'] > MAX_SKIN_BORDER_SIDES:
        reasons.append('Use a plain cloth')
    if scores['vein_signal'] < MIN_VEIN_SIGNAL:
        reasons.append(NO_VEINS)
    return {'passed': not reasons, 'scores': scores, 'reasons': reasons}
