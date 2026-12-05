"""Step 6.1: software-render the model from the front (+z, orthographic, 1600 px) and keep per-pixel UV, normal, depth.
Usage: python 1_render_front.py <dir containing arm.glb>   (assumes the model is upright, scanned side facing +z)"""
import trimesh, numpy as np, cv2, sys
import os; D = sys.argv[1]; s = trimesh.load(os.path.join(D, 'arm.glb')); g = list(s.geometry.values())[0]
V = np.asarray(g.vertices).copy(); F = g.faces; UV = g.visual.uv.copy()
tex = np.array(g.visual.material.baseColorTexture.convert('RGB'))[:, :, ::-1]; T = tex.shape[0]
N = 1600; pad = 0.04
x, y, z = V[:, 0], V[:, 1], V[:, 2]                     # view from +z looking toward -z (model-viewer 0deg)
span = max(np.ptp(x), np.ptp(y))*(1+2*pad)
cx, cy = (x.max()+x.min())/2, (y.max()+y.min())/2
px = (x-cx)/span*N + N/2; py = (cy-y)/span*N + N/2
zbuf = np.full((N, N), -np.inf, np.float32); uvimg = np.full((N, N, 2), -1, np.float32); nimg = np.zeros((N, N, 3), np.float32); VN = np.asarray(g.vertex_normals)
for f in F:
    a, b, c = f; xs = px[[a, b, c]]; ys = py[[a, b, c]]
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
P = lambda f: os.path.join(D, f); np.save(P('front_n.npy'), nimg); np.save(P('front_z.npy'), zbuf); cv2.imwrite(P('front.png'), img); np.save(P('front_uv.npy'), uvimg); np.save(P('front_mask.npy'), mask)
print('done', mask.sum())
