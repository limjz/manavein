"""Step 6.2-6.5: trace raised veins from the 3D shape (normals) and bake them into a copy of the texture.
Usage: python 2_trace_bake.py <dir>   (after 1_render_front.py). Writes skel.npy, trace_front.jpg, tex_veinmap.jpg"""
import sys, os
import numpy as np,cv2,trimesh,json
D=sys.argv[1]; P=lambda f: os.path.join(D,f)
from skimage.filters import frangi, apply_hysteresis_threshold
from skimage.morphology import skeletonize, remove_small_objects
from skimage.measure import label
n=np.load(P('front_n.npy'));mask=np.load(P('front_mask.npy'));uv=np.load(P('front_uv.npy'));zb=np.load(P('front_z.npy'))
N=mask.shape[0];nn=n/np.maximum(np.linalg.norm(n,axis=2,keepdims=True),1e-6)
nx=cv2.GaussianBlur(nn[...,0],(0,0),2.5);ny=cv2.GaussianBlur(nn[...,1],(0,0),2.5)
ridge=np.gradient(nx,axis=1)-np.gradient(ny,axis=0)
rows=np.where(mask.any(1))[0];top,bot=rows.min(),rows.max();L=bot-top
er=cv2.erode(mask.astype(np.uint8),np.ones((33,33),np.uint8)).astype(bool)
zone=er.copy();zone[:top+int(.07*L)]=0;zone[top+int(.74*L):]=0
z=ridge/ridge[zone].std()
E=frangi(z,sigmas=[3,5,7,9],black_ridges=False);E[~zone]=0;E/=np.percentile(E[zone],99.3)
m=apply_hysteresis_threshold(E,0.10,0.30)&zone
sk=skeletonize(m);lb=label(sk,connectivity=2)
keep=np.zeros_like(sk)
for i in range(1,lb.max()+1):
    c=lb==i
    if c.sum()>=60: keep|=c
print('segments',label(keep,connectivity=2).max(),'px',keep.sum())
np.save(P('skel.npy'),keep)
img=cv2.imread(P('front.png'));o=img.copy();o[cv2.dilate(keep.astype(np.uint8),np.ones((5,5)))>0]=(210,120,20)
cv2.imwrite(P('trace_front.jpg'),cv2.resize(o,(800,800)))
# bake
g=list(trimesh.load(P('arm.glb')).geometry.values())[0]
tex=np.array(g.visual.material.baseColorTexture.convert('RGB'))[:,:,::-1].copy();T=tex.shape[0]
lay=np.zeros(tex.shape[:2],np.uint8)
ys,xs=np.where(cv2.dilate(keep.astype(np.uint8),np.ones((5,5)))>0)
for y,x in zip(ys,xs):
    u,v=uv[y,x]
    if u<0: continue
    cv2.circle(lay,(int(u*T),int((1-v)*T)),5,255,-1)
lay=cv2.GaussianBlur(lay,(0,0),1.2).astype(np.float32)/255*0.85
out=(tex*(1-lay[...,None])+np.array([210,120,20])*lay[...,None]).astype(np.uint8)
cv2.imwrite(P('tex_veinmap.jpg'),out,[cv2.IMWRITE_JPEG_QUALITY,88])
