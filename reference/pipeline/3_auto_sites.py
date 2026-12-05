"""Step 7. Usage: python 3_auto_sites.py <dir>  -> sites_auto.json (sites A-D, vein points, elbow/wrist heights), auto_sites.jpg
Pick practice sites A-D automatically from a traced vein skeleton (no human input).
Needs, in <dir>: arm.glb, skel.npy (or vein_skel.npy), front_mask.npy, front_z.npy, front_n.npy, front.png
Assumes the arm is upright (elbow at top, fist at bottom) and the scanned side faces the camera (+z)."""
import sys, json, numpy as np, cv2, trimesh, os
from skimage.measure import label
d = sys.argv[1]
sk = np.load(os.path.join(d, 'skel.npy') if os.path.exists(os.path.join(d, 'skel.npy')) else os.path.join(d, 'vein_skel.npy')).astype(bool)
mask = np.load(os.path.join(d, 'front_mask.npy')); zb = np.load(os.path.join(d, 'front_z.npy')); nrm = np.load(os.path.join(d, 'front_n.npy'))
g = list(trimesh.load(os.path.join(d, 'arm.glb')).geometry.values())[0]; V = g.vertices; N = mask.shape[0]
span = max(np.ptp(V[:, 0]), np.ptp(V[:, 1]))*1.08; cx, cy = (V[:, 0].max()+V[:, 0].min())/2, (V[:, 1].max()+V[:, 1].min())/2
rows = np.where(mask.any(1))[0]; r0, r1 = rows.min(), rows.max()
front = cv2.imread(os.path.join(d, 'front.png')); ycc = cv2.cvtColor(front, cv2.COLOR_BGR2YCrCb).astype(int)
# 1) elbow line: skip a tourniquet or sleeve at the top (rows in the top 25% whose colour is not skin)
ref = np.median(ycc[int(r0+0.4*(r1-r0)):int(r0+0.5*(r1-r0))][mask[int(r0+0.4*(r1-r0)):int(r0+0.5*(r1-r0))]], axis=0)
top = r0
for y in range(r0, int(r0+0.25*(r1-r0))):
    m = mask[y]
    if m.sum() < 5: continue
    skin = (np.abs(ycc[y, m, 1]-ref[1]) < 12) & (np.abs(ycc[y, m, 2]-ref[2]) < 12)
    if skin.mean() < 0.6: top = y + int(0.02*(r1-r0))      # still on the band: move the elbow line below it
# 2) wrist line: the narrowest row between 55% and 92% of the arm (between forearm and fist)
w = np.array([mask[y].sum() for y in range(r0, r1+1)])
lo, hi = int(0.55*(r1-r0)), int(0.92*(r1-r0)); wrist = r0 + lo + int(np.argmin(cv2.GaussianBlur(w[lo:hi].astype(np.float32).reshape(-1, 1), (1, 0), 6).ravel()))
L = wrist - top
def frac(y): return (y-top)/L          # 0 = elbow line, 1 = wrist line
def centre(y):                       # middle of the arm at this row
    xs = np.where(mask[y])[0]; return (xs.min()+xs.max())/2, (xs.max()-xs.min())/2
lb = label(sk, connectivity=2); sizes = np.bincount(lb.ravel()); sizes[0] = 0
ys, xs = np.where(sk); comp = lb[ys, xs]; f = frac(ys)
off = np.array([abs(x-centre(y)[0])/max(centre(y)[1], 1) for x, y in zip(xs, ys)])   # 0 = centre line, 1 = arm edge
def pick(lo, hi, score, exclude=None):
    ok = (f >= lo) & (f <= hi) & (off < 0.75)
    if exclude is not None: ok &= exclude
    if not ok.any(): return None
    i = np.argmax(np.where(ok, score, -1e9)); return xs[i], ys[i], comp[i]
out = {}
# A: inner elbow band, prefer long veins near the centre line
a = pick(0.10, 0.32, sizes[comp]/sizes.max() - 1.2*off)
if a: out['A'] = a
# B: same band, a different vein, further to the side
if a: b = pick(0.08, 0.36, sizes[comp]/sizes.max() + 0.5*off, exclude=(comp != a[2]) & (off > 0.3) & (np.abs(f - frac(a[1])) < 0.12) & (np.hypot(xs-a[0], ys-a[1]) > 0.04*N))
else: b = None
if b: out['B'] = b
# C: mid forearm, on the longest nearby vein
c = pick(0.42, 0.62, sizes[comp]/sizes.max() - 0.8*off)
if c: out['C'] = c
# D: lower forearm, close to the wrist (the "avoid" example)
dd = pick(0.78, 0.95, sizes[comp]/sizes.max() - 0.5*off)
if dd: out['D'] = dd
res = {}
img = cv2.imread(os.path.join(d, 'front.png'))
img[cv2.dilate(sk.astype(np.uint8), np.ones((5, 5))) > 0] = (210, 120, 20)
for k, (x, y, _) in out.items():
    p = [(x+.5-N/2)/N*span+cx, cy-(y+.5-N/2)/N*span, float(zb[y, x])]; n = nrm[y, x]/np.linalg.norm(nrm[y, x])
    res[k] = [' '.join(f'{v:.4f}' for v in p), ' '.join(f'{v:.3f}' for v in n)]
    cv2.circle(img, (int(x), int(y)), 18, (40, 40, 230), 5); cv2.putText(img, k, (int(x)+24, int(y)+12), 0, 1.6, (0, 0, 0), 4)
missing = [k for k in 'ABCD' if k not in res]
def to3d(x, y): return [round((x+.5-N/2)/N*span+cx, 4), round(cy-(y+.5-N/2)/N*span, 4), round(float(zb[y, x]), 4)]
sel = np.arange(0, len(xs), max(1, len(xs)//400))
veins = [to3d(xs[i], ys[i]) for i in sel]
yel, ywr = to3d(0, top)[1], to3d(0, wrist)[1]
json.dump({'sites': res, 'missing': missing, 'veins': veins, 'elbowY': yel, 'wristY': ywr}, open(os.path.join(d, 'sites_auto.json'), 'w'))
cv2.line(img, (0, top), (N, top), (0, 160, 0), 3); cv2.line(img, (0, wrist), (N, wrist), (0, 160, 0), 3)
print(json.dumps({'sites': res, 'missing': missing, 'elbowY': yel, 'wristY': ywr, 'vein_points': len(veins)}))
cv2.imwrite(os.path.join(d, 'auto_sites.jpg'), cv2.resize(img, (800, 800)))
