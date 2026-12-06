import os, cv2, numpy as np, trimesh, json, struct, math
from PIL import Image, ImageFilter
from scipy import ndimage
from skimage.measure import marching_cubes
from scipy.spatial import cKDTree
BASE='/mnt/data/portrait-in-dots'; A=BASE+'/assets'
SRC_SIDE='/mnt/data/Monochrome Profile Bust with Wavy Hair.webp'
SRC_FRONT='/mnt/data/Featureless Clay Portrait in Suit.webp'
SRC_PHOTO='/mnt/data/Formal Portrait on Black Background(1).webp'
os.makedirs(A,exist_ok=True)

def load_rgb(p): return np.array(Image.open(p).convert('RGB'))
def largest(mask):
    n,lab,stats,_=cv2.connectedComponentsWithStats(mask.astype(np.uint8),8)
    if n<=1:return mask.astype(bool)
    k=1+np.argmax(stats[1:,cv2.CC_STAT_AREA]); return lab==k

def clay_cutout(src,name):
    im=load_rgb(src); im=cv2.resize(im,(1200,896),interpolation=cv2.INTER_AREA)
    g=cv2.cvtColor(im,cv2.COLOR_RGB2GRAY)
    # requested threshold, then close small gaps and retain largest bust silhouette
    m=(g<226).astype(np.uint8)
    m=cv2.morphologyEx(m,cv2.MORPH_CLOSE,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(9,9)),iterations=1)
    m=largest(m)
    m=ndimage.binary_fill_holes(m).astype(np.uint8)
    # remove detached low-value shadow below the bust by retaining the connected bust component
    alpha=cv2.GaussianBlur(m.astype(np.float32),(0,0),1.15)
    rgba=np.dstack([im,np.clip(alpha*255,0,255).astype(np.uint8)])
    Image.fromarray(im).save(f'{A}/{name}-1200x896.png')
    Image.fromarray(rgba).save(f'{A}/{name}-cutout.png')
    Image.fromarray((m*255).astype(np.uint8)).save(f'{A}/{name}-mask.png')
    return im,m

side,sm=clay_cutout(SRC_SIDE,'clay-side')
front,fm=clay_cutout(SRC_FRONT,'clay-front')
# Photo extraction: black background trimap. Close neck/collar gaps, retain central connected silhouette.
photo=load_rgb(SRC_PHOTO)
# Scale photo into 16:9 canvas while preserving original aspect (already ~16:9)
photo=cv2.resize(photo,(1920,1080),interpolation=cv2.INTER_LANCZOS4)
gray=cv2.cvtColor(photo,cv2.COLOR_RGB2GRAY)
# Black studio background is zero; low threshold keeps dark suit edge pixels.
pm=(gray>2).astype(np.uint8)
pm=cv2.morphologyEx(pm,cv2.MORPH_CLOSE,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(13,13)),iterations=2)
pm=largest(pm)
pm=ndimage.binary_fill_holes(pm).astype(np.uint8)
# preserve hair flyaways with a soft 1.4px alpha edge
pa=cv2.GaussianBlur(pm.astype(np.float32),(0,0),1.35)
rgba=np.dstack([photo,np.clip(pa*255,0,255).astype(np.uint8)])
Image.fromarray(rgba).save(f'{A}/portrait-cutout.png')
Image.fromarray(photo).save(f'{A}/portrait-source.png')
Image.fromarray((pm*255).astype(np.uint8)).save(f'{A}/portrait-mask.png')

# Build a 2.5px-voxel volume by intersecting front and side silhouette extents.
# y rows share a 896px vertical canvas; x and z are independent orthogonal outlines.
H,W=896,1200; vox=2.5; ny=int(round(H/vox)); nx=int(round(W/vox)); nz=200
# downsample masks to voxel row/column grid with area interpolation
fsmall=cv2.resize(fm.astype(np.uint8),(nx,ny),interpolation=cv2.INTER_AREA)>0.18
ssmall=cv2.resize(sm.astype(np.uint8),(nx,ny),interpolation=cv2.INTER_AREA)>0.18
# Fill each row and smooth rowwise extents; image coordinates map to voxel coordinates.
def row_extents(mask, axis_len):
    lo=np.full(mask.shape[0],np.nan); hi=np.full(mask.shape[0],np.nan)
    for y,row in enumerate(mask):
        xs=np.flatnonzero(row)
        if len(xs): lo[y]=xs[0]; hi[y]=xs[-1]
    valid=np.flatnonzero(np.isfinite(lo))
    if not len(valid): raise RuntimeError('empty silhouette')
    yy=np.arange(len(lo)); lo=np.interp(yy,valid,lo[valid]); hi=np.interp(yy,valid,hi[valid])
    lo=ndimage.gaussian_filter1d(lo,7.0); hi=ndimage.gaussian_filter1d(hi,7.0)
    return lo,hi
fx0,fx1=row_extents(fsmall,nx); sz0,sz1=row_extents(ssmall,nx)
# map the 480-wide side silhouette coordinate into the 200-voxel depth axis
sz0=sz0*(nz/nx); sz1=sz1*(nz/nx)
# profile outline has x extent ~ depth; center it in z volume. Elliptical cross-sections.
vol=np.zeros((ny,nx,nz),dtype=np.uint8)
zz=np.arange(nz,dtype=np.float32)
for y in range(ny):
    xa,xb=fx0[y],fx1[y]
    za,zb=sz0[y],sz1[y]
    xc=(xa+xb)*.5; xr=max((xb-xa)*.5,1.0)
    zc=(za+zb)*.5; zr=max((zb-za)*.5,1.0)
    # center the profile's depth extent; smooth elliptical cross section
    xx=np.arange(nx,dtype=np.float32)
    # ellipse x-z membership for each x/z slice
    X=((xx-xc)/xr)**2
    Z=((zz-zc)/zr)**2
    row=(X[:,None]+Z[None,:])<=1.0
    vol[y]=row.astype(np.uint8)
# gentle 3D smoothing, then marching cubes
volf=ndimage.gaussian_filter(vol.astype(np.float32),sigma=(1.15,1.0,1.0))
verts,faces,normals,values=marching_cubes(volf,0.48,spacing=(vox,vox,vox),allow_degenerate=False)
# convert (y,x,z) to centered world xyz; y up
Y,X,Z=verts[:,0],verts[:,1],verts[:,2]
verts3=np.column_stack((X-W/2, H/2-Y, Z-(nz*vox)/2))
mesh=trimesh.Trimesh(vertices=verts3,faces=faces,process=True)
mesh=mesh.smoothed() if hasattr(mesh,'smoothed') else mesh
mesh.export(f'{BASE}/bust-mesh.glb')

# sample exactly 78,000 points across mesh; surface sampler + greedy blue-noise thinning/fill.
N=78000
pts,face_idx=trimesh.sample.sample_surface(mesh,N*3,seed=42)
face_norm=mesh.face_normals[face_idx]
# poisson-like spatial rejection in normalized 3D space; threshold tuned to keep a dense blue-noise distribution
scale=max(mesh.extents)
pnorm=pts/scale
rng=np.random.default_rng(42); order=rng.permutation(len(pts))
cell=0.0105; buckets={}; kept=[]
for idx in order:
    p=pnorm[idx]; key=tuple(np.floor(p/cell).astype(int))
    ok=True
    for dx in (-1,0,1):
      for dy in (-1,0,1):
       for dz in (-1,0,1):
        for j in buckets.get((key[0]+dx,key[1]+dy,key[2]+dz),[]):
         if np.linalg.norm(p-pnorm[j]) < cell*0.90: ok=False; break
        if not ok: break
       if not ok: break
      if not ok: break
    if ok:
      kept.append(idx); buckets.setdefault(key,[]).append(idx)
    if len(kept)>=N: break
# If greedy thinning retained fewer than target, fill with remaining random points (low collision risk).
if len(kept)<N:
    used=set(kept); rest=[i for i in range(len(pts)) if i not in used]
    kept.extend(rest[:N-len(kept)])
kept=np.array(kept[:N]); pts=pts[kept]; face_idx=face_idx[kept]; norms=mesh.face_normals[face_idx]

# brightness from local contrast + edge detail in front and side clay; face zone intentionally smoothed.
def sample_map(img, x, y):
    h,w=img.shape[:2]; xi=np.clip(np.rint(x).astype(int),0,w-1); yi=np.clip(np.rint(y).astype(int),0,h-1)
    return img[yi,xi]
fg=cv2.cvtColor(front,cv2.COLOR_RGB2GRAY).astype(np.float32)/255
sg=cv2.cvtColor(side,cv2.COLOR_RGB2GRAY).astype(np.float32)/255
fblur=cv2.GaussianBlur(fg,(0,0),5); sblur=cv2.GaussianBlur(sg,(0,0),5)
fedge=cv2.Laplacian(fg,cv2.CV_32F,ksize=3); sedge=cv2.Laplacian(sg,cv2.CV_32F,ksize=3)
# world to front and side source coordinates
px=pts[:,0]+W/2; py=H/2-pts[:,1]; pz=pts[:,2]+(nz*vox)/2
cf=sample_map(fg,px,py); lf=np.abs(sample_map(fedge,px,py)); cs=sample_map(sg,pz,py); ls=np.abs(sample_map(sedge,pz,py))
bri=0.48+0.24*(cf-0.5)+0.22*(cs-0.5)+0.45*(lf+ls)
# smooth featureless face oval: flatten contrast in front central face region
face_zone=(px>500)&(px<700)&(py>220)&(py<550)
bri[face_zone]=0.57+0.05*(cf[face_zone]-0.5)
# reduce upward-facing ledges, retain hair detail
up=np.clip(norms[:,1],0,1)
bri*=1.0-0.22*up
bri=np.clip((bri-bri.min())/(bri.max()-bri.min()+1e-6),0,1)
rands=rng.random(N).astype(np.float32)
# x,y,z,nx,ny,nz,random,brightness little-endian float32
records=np.column_stack([pts.astype(np.float32),norms.astype(np.float32),rands,bri.astype(np.float32)]).astype('<f4')
records.tofile(f'{BASE}/dots.bin')
# Also compact JSON metadata
meta={'count':N,'stride_floats':8,'voxel_px':vox,'clay_size':[1200,896],'geometry':'front/side silhouette intersection with elliptical cross-sections','depth_anything_v2':'not run in this offline build; see README for exact model command','point_file':'dots.bin'}
open(f'{BASE}/assets/metadata.json','w').write(json.dumps(meta,indent=2))
print('built',mesh.vertices.shape,mesh.faces.shape,records.shape,'photo alpha',pm.sum(),'mask',fm.sum(),sm.sum())
