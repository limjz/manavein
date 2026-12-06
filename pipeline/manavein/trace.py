"""Vein trace on a 3D arm model (plan steps 6-7). Ported from reference/pipeline/1_render_front.py,
2_trace_bake.py and 3_auto_sites.py; the algorithms are unchanged, only file I/O became function arguments.
Assumes the model is upright (elbow at top, fist at bottom) with the scanned side facing +z."""
import cv2
import numpy as np
from skimage.filters import apply_hysteresis_threshold, frangi
from skimage.measure import label
from skimage.morphology import skeletonize

VEIN_BGR = (210, 120, 20)


def texture_bgr(g):
    return np.array(g.visual.material.baseColorTexture.convert('RGB'))[:, :, ::-1].copy()


def render_front(g, N=1600, pad=0.04):
    """Orthographic render from +z with per-pixel UV, normal and depth (software rasteriser)."""
    V = np.asarray(g.vertices); F = g.faces; UV = np.asarray(g.visual.uv)
    tex = texture_bgr(g); T = tex.shape[0]
    x, y, z = V[:, 0], V[:, 1], V[:, 2]
    span = max(np.ptp(x), np.ptp(y))*(1+2*pad)
    cx, cy = (x.max()+x.min())/2, (y.max()+y.min())/2
    px = (x-cx)/span*N + N/2; py = (cy-y)/span*N + N/2
    zbuf = np.full((N, N), -np.inf, np.float32); uvimg = np.full((N, N, 2), -1, np.float32)
    nimg = np.zeros((N, N, 3), np.float32); VN = np.asarray(g.vertex_normals)
    for a, b, c in F:
        xs = px[[a, b, c]]; ys = py[[a, b, c]]
        x0, x1 = int(max(0, np.floor(xs.min()))), int(min(N-1, np.ceil(xs.max())))
        y0, y1 = int(max(0, np.floor(ys.min()))), int(min(N-1, np.ceil(ys.max())))
        if x1 < x0 or y1 < y0: continue
        gx, gy = np.meshgrid(np.arange(x0, x1+1)+0.5, np.arange(y0, y1+1)+0.5)
        d = (ys[1]-ys[2])*(xs[0]-xs[2]) + (xs[2]-xs[1])*(ys[0]-ys[2])
        if abs(d) < 1e-12: continue
        w0 = ((ys[1]-ys[2])*(gx-xs[2]) + (xs[2]-xs[1])*(gy-ys[2]))/d
        w1 = ((ys[2]-ys[0])*(gx-xs[2]) + (xs[0]-xs[2])*(gy-ys[2]))/d
        w2 = 1-w0-w1; inside = (w0 >= 0) & (w1 >= 0) & (w2 >= 0)
        if not inside.any(): continue
        zz = w0*z[a] + w1*z[b] + w2*z[c]
        sub = zbuf[y0:y1+1, x0:x1+1]; upd = inside & (zz > sub)
        if not upd.any(): continue
        sub[upd] = zz[upd]
        u = w0*UV[a, 0]+w1*UV[b, 0]+w2*UV[c, 0]; v = w0*UV[a, 1]+w1*UV[b, 1]+w2*UV[c, 1]
        uvs = uvimg[y0:y1+1, x0:x1+1]; uvs[upd, 0] = u[upd]; uvs[upd, 1] = v[upd]
        nn = nimg[y0:y1+1, x0:x1+1]
        for k in range(3): nn[upd, k] = (w0*VN[a, k]+w1*VN[b, k]+w2*VN[c, k])[upd]
    mask = uvimg[:, :, 0] >= 0
    tx = np.clip((uvimg[:, :, 0]*T).astype(int), 0, T-1); ty = np.clip(((1-uvimg[:, :, 1])*T).astype(int), 0, T-1)
    img = np.full((N, N, 3), 255, np.uint8); img[mask] = tex[ty[mask], tx[mask]]
    return dict(n=nimg, z=zbuf, uv=uvimg, mask=mask, img=img, span=span, cx=cx, cy=cy, N=N)


def trace(R):
    """Raised veins from the 3D shape: ridge map from normals -> Frangi -> hysteresis -> skeleton (>= 60 px paths).
    Returns (skeleton bool array, number of segments)."""
    n, mask = R['n'], R['mask']
    nn = n/np.maximum(np.linalg.norm(n, axis=2, keepdims=True), 1e-6)
    nx = cv2.GaussianBlur(nn[..., 0], (0, 0), 2.5); ny = cv2.GaussianBlur(nn[..., 1], (0, 0), 2.5)
    ridge = np.gradient(nx, axis=1)-np.gradient(ny, axis=0)
    rows = np.where(mask.any(1))[0]; top, bot = rows.min(), rows.max(); L = bot-top
    zone = cv2.erode(mask.astype(np.uint8), np.ones((33, 33), np.uint8)).astype(bool)
    zone[:top+int(.07*L)] = 0; zone[top+int(.74*L):] = 0       # drop tourniquet strip and hand
    z = ridge/ridge[zone].std()
    E = frangi(z, sigmas=[3, 5, 7, 9], black_ridges=False); E[~zone] = 0; E /= np.percentile(E[zone], 99.3)
    m = apply_hysteresis_threshold(E, 0.10, 0.30) & zone
    lb = label(skeletonize(m), connectivity=2)
    sizes = np.bincount(lb.ravel()); sizes[0] = 0
    keep = np.isin(lb, np.where(sizes >= 60)[0])
    return keep, int(label(keep, connectivity=2).max())


def bake(tex, uv, keep):
    """Paint the traced skeleton into a copy of the texture (blue, 0.85 opacity)."""
    T = tex.shape[0]; lay = np.zeros(tex.shape[:2], np.uint8)
    ys, xs = np.where(cv2.dilate(keep.astype(np.uint8), np.ones((5, 5))) > 0)
    for y, x in zip(ys, xs):
        u, v = uv[y, x]
        if u < 0: continue
        cv2.circle(lay, (int(u*T), int((1-v)*T)), 5, 255, -1)
    lay = cv2.GaussianBlur(lay, (0, 0), 1.2).astype(np.float32)/255*0.85
    # float32 keeps the 4096x4096x3 temporaries at half the memory of float64 (import peaked ~1.4 GB)
    return (tex*(1-lay[..., None])+np.array(VEIN_BGR, np.float32)*lay[..., None]).astype(np.uint8)


def _to3d(R, x, y):
    N, span = R['N'], R['span']
    return [round(float((x+.5-N/2)/N*span+R['cx']), 4), round(float(R['cy']-(y+.5-N/2)/N*span), 4), round(float(R['z'][y, x]), 4)]


def _unit(v):
    return [round(float(c), 3) for c in v/np.linalg.norm(v)]


def _surface(R, x, y):
    return {'position': _to3d(R, x, y), 'normal': _unit(R['n'][y, x])}


def _path(R, xs, ys, points=14):
    """Ordered surface points down one segment, for drawing it as its own line. At a fork it keeps to one branch."""
    rows = np.unique(ys)
    out, prev = [], None
    for y in rows[np.unique(np.linspace(0, len(rows)-1, min(points, len(rows))).round().astype(int))]:
        at = xs[ys == y]
        prev = at[np.argmin(np.abs(at - (np.median(at) if prev is None else prev)))]
        out.append(_surface(R, int(prev), int(y)))
    return out


def arm_guides(R, row, length):
    """Schematic positions around the elbow site, for teaching illustrations only: none of these come from the scan.
    nerve and artery are keyed by the little-finger side of the view, mcv by the thumb side."""
    mask = R['mask']
    def line(rows, offs):
        out = []
        for y, off in zip(rows.astype(int), offs):
            xs = np.where(mask[min(max(y, 0), R['N']-1)])[0]
            if not len(xs): continue
            x = int(round((xs.min()+xs.max())/2 + off*(xs.max()-xs.min())/2))
            if mask[y, x]: out.append(_surface(R, x, int(y)))
        return out
    along = np.linspace(row-0.18*length, row+0.18*length, 9)
    across = np.linspace(row-0.12*length, row+0.12*length, 9)  # top to bottom
    sides = (('view_left', -1), ('view_right', 1))
    return {'artery': {k: line(along, [s*0.2]*9) for k, s in sides},
            'nerve': {k: line(along, [s*0.42]*9) for k, s in sides},
            'mcv': {k: line(across, np.linspace(-s*0.35, s*0.45, 9)) for k, s in sides}}


def vein_segments(R, lb, top, wrist):
    """Position and direction of every traced segment, the input for naming veins.
    off: -1 = viewer's left edge, +1 = right edge. band: 0 = elbow line, 1 = wrist line.
    angle: degrees from vertical, positive when the lower end lies further to the viewer's right."""
    mask = R['mask']
    out = []
    for i in range(1, int(lb.max())+1):
        ys, xs = np.where(lb == i)
        if not len(xs): continue
        rows = [np.where(mask[y])[0] for y in ys]
        off = np.mean([(x-(r.min()+r.max())/2)/max((r.max()-r.min())/2, 1) for x, r in zip(xs, rows)])
        p = np.c_[xs, ys].astype(float); p -= p.mean(0)
        v = np.linalg.eigh(p.T@p)[1][:, -1]
        if v[1] < 0: v = -v
        mid = np.argsort(ys, kind='stable')[len(ys)//2]
        out.append(dict(id=i, path=_path(R, xs, ys), off=round(float(off), 2), band=round(float(np.mean(ys-top)/(wrist-top)), 2),
                        angle=round(float(np.degrees(np.arctan2(v[0], v[1])))), length=int(len(xs)),
                        anchor=_to3d(R, xs[mid], ys[mid]), normal=_unit(R['n'][ys[mid], xs[mid]])))
    return out


def arm_edges(R, top, wrist):
    """Surface points just inside the arm outline on the lower forearm, where the thumb / little-finger markers sit."""
    y = top+int(0.68*(wrist-top))  # between sites C and D, so the labels do not cover them
    xs = np.where(R['mask'][y])[0]
    inset = max(1, len(xs)//20)
    return {k: {'position': _to3d(R, x, y), 'normal': _unit(R['n'][y, x])}
            for k, x in (('view_left', xs[inset]), ('view_right', xs[-1-inset]))}


def auto_sites(R, sk):
    """Sites A-D, elbow/wrist lines and ~400 vein points (plan step 7 / appendix A.6). Never invents a site."""
    mask, zb, nrm, front, span, cx, cy, N = (R[k] for k in ('mask', 'z', 'n', 'img', 'span', 'cx', 'cy', 'N'))
    rows = np.where(mask.any(1))[0]; r0, r1 = rows.min(), rows.max()
    ycc = cv2.cvtColor(front, cv2.COLOR_BGR2YCrCb).astype(int)
    # 1) elbow line: skip a tourniquet or sleeve at the top (rows in the top 25% whose colour is not skin)
    band = slice(int(r0+0.4*(r1-r0)), int(r0+0.5*(r1-r0)))
    ref = np.median(ycc[band][mask[band]], axis=0)
    top = r0
    for y in range(r0, int(r0+0.25*(r1-r0))):
        m = mask[y]
        if m.sum() < 5: continue
        skin = (np.abs(ycc[y, m, 1]-ref[1]) < 12) & (np.abs(ycc[y, m, 2]-ref[2]) < 12)
        if skin.mean() < 0.6: top = y + int(0.02*(r1-r0))
    # 2) wrist line: the narrowest row between 55% and 92% of the arm
    w = np.array([mask[y].sum() for y in range(r0, r1+1)])
    lo, hi = int(0.55*(r1-r0)), int(0.92*(r1-r0))
    wrist = r0 + lo + int(np.argmin(cv2.GaussianBlur(w[lo:hi].astype(np.float32).reshape(-1, 1), (1, 0), 6).ravel()))
    L = wrist - top
    def frac(y): return (y-top)/L                     # 0 = elbow line, 1 = wrist line
    def centre(y):
        xs_ = np.where(mask[y])[0]; return (xs_.min()+xs_.max())/2, (xs_.max()-xs_.min())/2
    lb = label(sk, connectivity=2); sizes = np.bincount(lb.ravel()); sizes[0] = 0
    ys, xs = np.where(sk); comp = lb[ys, xs]; f = frac(ys)
    off = np.array([abs(x-centre(y)[0])/max(centre(y)[1], 1) for x, y in zip(xs, ys)])   # 0 = centre, 1 = edge
    rel = sizes[comp]/max(sizes.max(), 1)
    def pick(lo, hi, score, exclude=None):
        ok = (f >= lo) & (f <= hi) & (off < 0.75)
        if exclude is not None: ok &= exclude
        if not ok.any(): return None
        i = np.argmax(np.where(ok, score, -1e9)); return xs[i], ys[i], comp[i]
    out = {}
    a = pick(0.10, 0.32, rel - 1.2*off)
    if a: out['A'] = a
    b = pick(0.08, 0.36, rel + 0.5*off, exclude=(comp != a[2]) & (off > 0.3) & (np.abs(f - frac(a[1])) < 0.12)
             & (np.hypot(xs-a[0], ys-a[1]) > 0.04*N)) if a else None
    if b: out['B'] = b
    c = pick(0.42, 0.62, rel - 0.8*off)
    if c: out['C'] = c
    dd = pick(0.78, 0.95, rel - 0.5*off)
    if dd: out['D'] = dd

    def to3d(x, y): return _to3d(R, x, y)
    sites = {}
    dbg = front.copy(); dbg[cv2.dilate(sk.astype(np.uint8), np.ones((5, 5))) > 0] = VEIN_BGR
    for k, (x, y, _) in out.items():
        nv = nrm[y, x]/np.linalg.norm(nrm[y, x])
        sites[k] = (to3d(x, y), [round(float(v), 3) for v in nv])
        cv2.circle(dbg, (int(x), int(y)), 18, (40, 40, 230), 5); cv2.putText(dbg, k, (int(x)+24, int(y)+12), 0, 1.6, (0, 0, 0), 4)
    cv2.line(dbg, (0, top), (N, top), (0, 160, 0), 3); cv2.line(dbg, (0, wrist), (N, wrist), (0, 160, 0), 3)
    sel = np.arange(0, len(xs), max(1, len(xs)//400))
    return dict(sites=sites, missing=[k for k in 'ABCD' if k not in sites],
                veins=[to3d(xs[i], ys[i]) for i in sel],
                elbowY=to3d(0, top)[1], wristY=to3d(0, wrist)[1], debug=dbg,
                site_segment={k: int(c) for k, (_, _, c) in out.items()},
                segments=vein_segments(R, lb, int(top), int(wrist)), edges=arm_edges(R, int(top), int(wrist)),
                guides=arm_guides(R, int(out['A'][1]), int(wrist-top)) if 'A' in out else None)
