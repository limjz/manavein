"""Step 3B: arm-only cut-out from a phone photo with two taps (elbow, fist). Ported from reference/pipeline/0_cutout.py.
Output is re-encoded by OpenCV, so no EXIF (location, device) is carried over."""
import cv2
import numpy as np
from scipy import ndimage as nd


def cutout(path, seed_xy, out, size=1024, fist_xy=None):
    sq, mask, frac = cutout_array(cv2.imread(path), seed_xy, fist_xy, size)
    cv2.imwrite(out, sq)
    return frac


def cutout_array(bgr, seed_xy, fist_xy=None, size=1024):
    """Returns (square cut-out on white, arm mask in the photo's own coordinates, arm fraction of the photo).
    Raises ValueError('arm not found') when the elbow tap is not on a skin region (the reference picked the background)."""
    H, W = bgr.shape[:2]
    ycc = cv2.cvtColor(bgr, cv2.COLOR_BGR2YCrCb); Y, Cr, Cb = [ycc[..., i].astype(int) for i in range(3)]
    sx, sy = int(seed_xy[0]*W), int(seed_xy[1]*H)
    r = max(6, W//60); pc = (Cr[sy-r:sy+r, sx-r:sx+r].mean(), Cb[sy-r:sy+r, sx-r:sx+r].mean())
    skin = (np.abs(Cr-pc[0]) < 14) & (np.abs(Cb-pc[1]) < 14) & (Y > 60)
    skin = nd.binary_opening(skin, iterations=2); skin = nd.binary_closing(skin, iterations=4)
    lb, _ = nd.label(skin)
    if lb[sy, sx] == 0: raise ValueError('arm not found')
    seed = lb == lb[sy, sx]
    gm = np.full((H, W), cv2.GC_BGD, np.uint8)
    gm[nd.binary_dilation(seed, iterations=12)] = cv2.GC_PR_BGD
    gm[seed] = cv2.GC_PR_FGD; gm[nd.binary_erosion(seed, iterations=8)] = cv2.GC_FGD
    cv2.grabCut(bgr, gm, None, np.zeros((1, 65)), np.zeros((1, 65)), 5, cv2.GC_INIT_WITH_MASK)
    m = (gm == cv2.GC_FGD) | (gm == cv2.GC_PR_FGD)
    lb, _ = nd.label(m); m = lb == lb[sy, sx]; m = nd.binary_fill_holes(m)
    loose = (np.abs(Cr-pc[0]) < 22) & (np.abs(Cb-pc[1]) < 22) & (Y > 45)   # drop non-skin bits GrabCut let in
    m &= nd.binary_closing(loose, iterations=3); m = nd.binary_fill_holes(m)
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (max(9, W//80),)*2)   # cut off thin strips (book edge, table chips)
    m = cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_OPEN, k).astype(bool)
    lb, _ = nd.label(m)
    if lb[sy, sx] == 0: raise ValueError('arm not found')
    m = lb == lb[sy, sx]; mask = m.copy()
    if fist_xy is not None:   # rotate so the elbow->fist direction points straight down
        fx, fy = fist_xy[0]*W, fist_xy[1]*H
        ang = np.degrees(np.arctan2(fx - sx, fy - sy))
        Rm = cv2.getRotationMatrix2D((W/2, H/2), -ang, 1.0)
        c, s_ = abs(Rm[0, 0]), abs(Rm[0, 1]); nW, nH = int(H*s_ + W*c), int(H*c + W*s_)
        Rm[0, 2] += nW/2 - W/2; Rm[1, 2] += nH/2 - H/2
        bgr = cv2.warpAffine(bgr, Rm, (nW, nH), flags=cv2.INTER_CUBIC, borderValue=(255, 255, 255))
        m = cv2.warpAffine(m.astype(np.uint8), Rm, (nW, nH), flags=cv2.INTER_NEAREST).astype(bool)
    a = cv2.GaussianBlur(m.astype(np.float32), (0, 0), 1.2)[..., None]
    comp = (bgr*a + 255*(1-a)).astype(np.uint8)
    ys, xs = np.where(m); y0, y1, x0, x1 = ys.min(), ys.max(), xs.min(), xs.max()
    crop = comp[y0:y1+1, x0:x1+1]; S = int(max(crop.shape[:2])*1.1)
    sq = np.full((S, S, 3), 255, np.uint8); oy, ox = (S-crop.shape[0])//2, (S-crop.shape[1])//2
    sq[oy:oy+crop.shape[0], ox:ox+crop.shape[1]] = crop
    return cv2.resize(sq, (size, size), interpolation=cv2.INTER_AREA), mask, float(mask.mean())
