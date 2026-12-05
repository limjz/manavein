"""Step 3B. Usage: python 0_cutout.py <photo> <elbow_x 0-1> <elbow_y 0-1> <out.png> <fist_x 0-1> <fist_y 0-1>  (tap positions as fractions of width/height)
Arm-only cut-out: skin-colour mask + GrabCut, keep the region under a seed point (a tap on the forearm)."""
import sys, numpy as np, cv2
from scipy import ndimage as nd
def cutout(path, seed_xy, out, size=1024, fist_xy=None):
    bgr = cv2.imread(path); H, W = bgr.shape[:2]
    ycc = cv2.cvtColor(bgr, cv2.COLOR_BGR2YCrCb); Y, Cr, Cb = [ycc[..., i].astype(int) for i in range(3)]
    sx, sy = int(seed_xy[0]*W), int(seed_xy[1]*H)
    r = max(6, W//60); pc = (Cr[sy-r:sy+r, sx-r:sx+r].mean(), Cb[sy-r:sy+r, sx-r:sx+r].mean())
    skin = (np.abs(Cr-pc[0]) < 14) & (np.abs(Cb-pc[1]) < 14) & (Y > 60)
    skin = nd.binary_opening(skin, iterations=2); skin = nd.binary_closing(skin, iterations=4)
    lb, _ = nd.label(skin); seed = lb == lb[sy, sx]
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
    lb, _ = nd.label(m); m = lb == lb[sy, sx]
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
    cv2.imwrite(out, cv2.resize(sq, (size, size), interpolation=cv2.INTER_AREA))
    return float(m.mean())
if __name__ == '__main__':
    f = (float(sys.argv[5]), float(sys.argv[6])) if len(sys.argv) > 6 else None
    print(cutout(sys.argv[1], (float(sys.argv[2]), float(sys.argv[3])), sys.argv[4], fist_xy=f))
