from PIL import Image,ImageDraw,ImageFont,ImageFilter
import numpy as np, trimesh, os
B='/mnt/data/portrait-in-dots'; A=B+'/assets'; S=B+'/screenshots';os.makedirs(S,exist_ok=True)
# Cutout review
side=Image.open(A+'/clay-side-cutout.png').convert('RGBA').resize((600,448))
front=Image.open(A+'/clay-front-cutout.png').convert('RGBA').resize((600,448))
photo=Image.open(A+'/portrait-cutout.png').convert('RGBA').resize((600,338))
canvas=Image.new('RGB',(1240,940),(238,238,238));d=ImageDraw.Draw(canvas)
d.text((30,18),'CUTOUT CHECK  /  FRONT + PROFILE + PHOTO',fill=(30,30,30))
canvas.paste(front,(20,65),front);canvas.paste(side,(620,65),side);canvas.paste(photo,(320,540),photo)
canvas.save(S+'/cutouts-check.png')
# Geometry views using mesh point samples
mesh=trimesh.load(B+'/bust-mesh.glb',force='mesh')
pts,fi=trimesh.sample.sample_surface(mesh,35000,seed=9); bri=np.clip((pts[:,1]-pts[:,1].min())/np.ptp(pts[:,1]),0,1)
W,H=640,620; panels=[]
for ang in [0,np.deg2rad(30),np.deg2rad(90)]:
    x=pts[:,0]*np.cos(ang)+pts[:,2]*np.sin(ang); z=-pts[:,0]*np.sin(ang)+pts[:,2]*np.cos(ang); y=pts[:,1]
    im=Image.new('RGB',(W,H),(250,250,250)); dr=ImageDraw.Draw(im)
    sc=min(460/(x.max()-x.min()),520/(y.max()-y.min()))
    xx=(x-(x.max()+x.min())/2)*sc+W/2; yy=H/2-(y-(y.max()+y.min())/2)*sc
    for X,Y,L in zip(xx,yy,bri):
        c=int(125+100*L);dr.ellipse((X-1,Y-1,X+1,Y+1),fill=(c,c,c))
    dr.text((20,18),['FRONT','30 DEG','SIDE'][[0,np.deg2rad(30),np.deg2rad(90)].index(ang)],fill=(60,60,60))
    panels.append(im)
out=Image.new('RGB',(W*3,H),(245,245,245))
for i,im in enumerate(panels):out.paste(im,(i*W,0))
out.save(S+'/geometry-check.png')
# Hero dot preview
f=np.fromfile(B+'/dots.bin',dtype='<f4').reshape(-1,8)
im=Image.new('RGB',(1440,900),(3,3,4));d=ImageDraw.Draw(im)
fontpath='/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed-Bold.ttf'
try: font=ImageFont.truetype(fontpath,230)
except: font=ImageFont.load_default()
# muted full-width DEVELOPER lettering
bbox=d.textbbox((0,0),'DEVELOPER',font=font);tw=bbox[2]-bbox[0];d.text(((1440-tw)//2,325),'DEVELOPER',font=font,fill=(54,54,56),stroke_width=0)
# fade lower letters with translucent dark overlay
# particles map normalized model projection
x=f[:,0]*.00202; y=f[:,1]*.00202
uvx=.5+x/1.3; uvy=.5-y/1.72
sx=uvx*1440; sy=uvy*900
bright=f[:,7]; rnd=f[:,6]
for X,Y,Bri,R in zip(sx,sy,bright,rnd):
    if 0<=X<1440 and 0<=Y<900:
        v=int(95+120*Bri); rr=0.6+R*1.1
        d.ellipse((X-rr,Y-rr,X+rr,Y+rr),fill=(v, max(3,int(v*.055)),max(6,int(v*.10))))
# faint specks
rng=np.random.default_rng(3)
for X,Y in zip(rng.integers(0,1440,400),rng.integers(0,900,400)):
    d.point((int(X),int(Y)),fill=(55,27,31))
im=im.filter(ImageFilter.GaussianBlur(.12))
im.save(S+'/hero-preview.png')
print('saved previews')
