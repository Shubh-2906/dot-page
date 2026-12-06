import os,base64,json,shutil
from pathlib import Path
B=Path('/mnt/data/portrait-in-dots'); A=B/'assets'
js=r'''import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.160.0/build/three.module.js';
const EMBEDDED=__EMBEDDED__;
const root=document.querySelector('#stage'), canvas=document.querySelector('#webgl');
const loader=document.querySelector('#loader'), pct=document.querySelector('#pct'), ring=document.querySelector('.ring');
const revealBtn=document.querySelector('#reveal');
const clock=new THREE.Clock();
let scene,camera,renderer,points,photoPlane,dust,photoTexture,positions,photoUV,baseColors,headPivot,bodyGroup;
let intro=0,reveal=0,revealTarget=0,tracking=true,loaded=false,lightSweep=0,mouse=new THREE.Vector2(0,0),smoothMouse=new THREE.Vector2(0,0),lastMove=0;
const uniforms={uTime:{value:0},uIntro:{value:0},uReveal:{value:0},uSweep:{value:0},uPointer:{value:new THREE.Vector2()},uLight:{value:0},uPixelRatio:{value:Math.min(devicePixelRatio,2)}};
function setProgress(v){const n=Math.max(0,Math.min(100,Math.round(v)));pct.textContent=n+'%';ring.style.setProperty('--p',n);}
async function loadBuffer(){
 if(EMBEDDED.dots){const raw=atob(EMBEDDED.dots),buf=new ArrayBuffer(raw.length),u=new Uint8Array(buf);for(let i=0;i<raw.length;i++)u[i]=raw.charCodeAt(i);setProgress(88);return buf;}
 const r=await fetch('./dots.bin');if(!r.ok)throw new Error('Could not load dots.bin');const total=Number(r.headers.get('content-length'))||0,reader=r.body.getReader();let chunks=[],got=0;
 while(true){const {done,value}=await reader.read();if(done)break;chunks.push(value);got+=value.length;setProgress(total?Math.min(88,Math.round(got/total*88)):65);}
 const out=new Uint8Array(got);let o=0;for(const c of chunks){out.set(c,o);o+=c.length;}return out.buffer;
}
function decodeImage(src){return new Promise((resolve,reject)=>{const im=new Image();im.onload=()=>resolve(im);im.onerror=reject;im.src=src;});}
function makeTexture(im){const t=new THREE.Texture(im);t.colorSpace=THREE.SRGBColorSpace;t.needsUpdate=true;t.minFilter=THREE.LinearMipmapLinearFilter;t.magFilter=THREE.LinearFilter;return t;}
const vertexShader=`
attribute vec3 aStart; attribute vec3 aNormal; attribute float aRandom; attribute float aBright; attribute vec2 aPhotoUV;
varying float vBright; varying float vRandom; varying vec2 vUV; varying vec3 vNormal;
uniform float uTime,uIntro,uReveal,uSweep,uPixelRatio; uniform vec2 uPointer; uniform float uLight;
void main(){
 vec3 p=mix(aStart,position,uIntro);
 float head= smoothstep(-0.10,0.22,position.y);
 float idle=sin(uTime*0.52+position.y*2.1)*0.008*(1.0-uReveal);
 float turn=clamp(uPointer.x,-1.0,1.0)*0.48*head*(1.0-uReveal);
 float shoulder=clamp(uPointer.x,-1.0,1.0)*0.11*(1.0-head)*(1.0-uReveal);
 float angle=turn+shoulder+idle;
 vec3 pivot=vec3(0.0,0.20,0.0); vec3 q=p-pivot;
 q.x=cos(angle)*q.x+sin(angle)*q.z; q.z=-sin(angle)*q.x+cos(angle)*q.z; p=q+pivot;
 // reveal presses the surface into the image plane, with a tiny band lift
 float band=smoothstep(uReveal-0.025,uReveal+0.025,1.0-aPhotoUV.y);
 float flatten=smoothstep(0.02,0.72,uReveal);
 p.z=mix(p.z,0.0,flatten);
 vec2 screenPhoto=vec2((aPhotoUV.x-0.5)*1.777, (0.5-aPhotoUV.y)*1.0);
 p.xy=mix(p.xy,screenPhoto,flatten);
 float sweepGlow=exp(-pow((aPhotoUV.y-(1.0-uSweep))*30.0,2.0));
 vec4 mv=modelViewMatrix*vec4(p,1.0); gl_Position=projectionMatrix*mv;
 float perspective=1.0/max(0.5,-mv.z);
 gl_PointSize=(1.2+aRandom*1.8)*uPixelRatio*perspective*(1.0+0.22*sweepGlow);
 vBright=clamp(aBright+0.22*sweepGlow,0.08,1.0); vRandom=aRandom; vUV=aPhotoUV; vNormal=aNormal;
}`;
const fragmentShader=`
uniform float uTime,uReveal,uLight; uniform vec2 uPointer; uniform sampler2D uPhoto;
varying float vBright,vRandom; varying vec2 vUV; varying vec3 vNormal;
void main(){ vec2 c=gl_PointCoord-0.5; float d=length(c); if(d>0.5)discard;
 float circle=1.0-smoothstep(0.39,0.5,d);
 vec3 crimson=vec3(0.64,0.035,0.055)*(0.70+vBright*0.48);
 vec3 photo=texture2D(uPhoto,vUV).rgb;
 vec3 col=mix(crimson,photo,smoothstep(0.08,0.84,uReveal));
 float key=max(dot(normalize(vNormal),normalize(vec3(-0.35,0.62,0.72))),0.0); float rim=pow(1.0-abs(normalize(vNormal).z),2.0);
 float cursorGlow=exp(-distance(vec2(vUV.x*2.0-1.0,(0.5-vUV.y)*2.0),uPointer)*4.2)*(1.0-uReveal);
 col*=0.84+0.18*key+0.13*rim; col+=vec3(0.24,0.055,0.07)*cursorGlow;
 float alpha=circle*(0.58+vBright*0.42)*(1.0-smoothstep(0.78,1.0,uReveal));
 gl_FragColor=vec4(col,alpha);
}`;
function makePoints(buf){const f=new Float32Array(buf);const count=f.length/8;positions=new Float32Array(count*3);const starts=new Float32Array(count*3),normals=new Float32Array(count*3),rand=new Float32Array(count),bright=new Float32Array(count),uv=new Float32Array(count*2),colors=new Float32Array(count*3);
 // geometry authored in voxel pixels; fit height with 12% scale-up over fit-to-height
 const s=0.00202;
 for(let i=0;i<count;i++){
  const x=f[i*8],y=f[i*8+1],z=f[i*8+2];
  const xx=x*s, yy=y*s, zz=z*s;
  positions.set([xx,yy,zz],i*3);normals.set([f[i*8+3],f[i*8+4],f[i*8+5]],i*3);rand[i]=f[i*8+6];bright[i]=f[i*8+7];
  // head remains proportionate; lower torso stretches to match portrait shoulder width
  const t=THREE.MathUtils.clamp((-yy+0.12)/0.55,0,1);const wide=1.0+0.27*t;
  const px=0.5+(xx*wide)/1.30;const py=0.5-yy/1.72;
  uv[i*2]=THREE.MathUtils.clamp(px,0,1);uv[i*2+1]=THREE.MathUtils.clamp(py,0,1);
  const a=0.60+bright[i]*0.40;colors.set([0.64*a,0.035*a,0.055*a],i*3);
  const ang=rand[i]*Math.PI*2,rad=0.52+rand[i]*0.08;starts.set([Math.cos(ang)*rad,Math.sin(ang)*rad,0],i*3);
 }
 const geo=new THREE.BufferGeometry();geo.setAttribute('position',new THREE.BufferAttribute(positions,3));geo.setAttribute('aStart',new THREE.BufferAttribute(starts,3));geo.setAttribute('aNormal',new THREE.BufferAttribute(normals,3));geo.setAttribute('aRandom',new THREE.BufferAttribute(rand,1));geo.setAttribute('aBright',new THREE.BufferAttribute(bright,1));geo.setAttribute('aPhotoUV',new THREE.BufferAttribute(uv,2));geo.setAttribute('color',new THREE.BufferAttribute(colors,3));
 const mat=new THREE.ShaderMaterial({transparent:true,depthWrite:false,blending:THREE.AdditiveBlending,uniforms:{...uniforms,uPhoto:{value:photoTexture}},vertexShader,fragmentShader});
 points=new THREE.Points(geo,mat);scene.add(points);
}
function makePhotoReveal(){const geo=new THREE.PlaneGeometry(3.4,1.92);const mat=new THREE.ShaderMaterial({transparent:true,depthWrite:false,uniforms:{uPhoto:{value:photoTexture},uReveal:{value:0},uTime:{value:0}},vertexShader:`varying vec2 vUv;void main(){vUv=uv;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}`,fragmentShader:`uniform sampler2D uPhoto;uniform float uReveal,uTime;varying vec2 vUv;void main(){vec2 grid=vec2(150.,84.);vec2 q=vUv*grid;vec2 f=fract(q)-0.5;float r=0.03+0.76*smoothstep(0.08,0.95,uReveal);float band=smoothstep(vUv.y-0.06,vUv.y+0.02,uReveal);band=mix(band,1.0,smoothstep(0.92,1.0,uReveal));float hole=1.0-smoothstep(r-0.035,r+0.015,length(f));float alpha=band*hole;vec4 c=texture2D(uPhoto,vUv);gl_FragColor=vec4(c.rgb,alpha);}`});photoPlane=new THREE.Mesh(geo,mat);photoPlane.position.z=-0.18;scene.add(photoPlane);}
function makeDust(){const n=700,arr=new Float32Array(n*3);for(let i=0;i<n;i++){arr[i*3]=(Math.random()-.5)*3.4;arr[i*3+1]=(Math.random()-.5)*2.2;arr[i*3+2]=-0.25-Math.random()*.5;}const g=new THREE.BufferGeometry();g.setAttribute('position',new THREE.BufferAttribute(arr,3));const m=new THREE.PointsMaterial({color:0x8b2632,size:0.006,transparent:true,opacity:.28,depthWrite:false});dust=new THREE.Points(g,m);scene.add(dust);}
function init(){scene=new THREE.Scene();scene.background=new THREE.Color(0x030303);camera=new THREE.OrthographicCamera(-1.78,1.78,1,-1,0.01,10);camera.position.set(0,0,4);renderer=new THREE.WebGLRenderer({canvas,antialias:true,alpha:false});renderer.setPixelRatio(Math.min(devicePixelRatio,2));renderer.setSize(innerWidth,innerHeight);renderer.outputColorSpace=THREE.SRGBColorSpace;makePoints(window.__dotsBuffer);makePhotoReveal();makeDust();window.addEventListener('resize',resize);root.addEventListener('pointermove',onPointer);revealBtn.addEventListener('click',toggleReveal);loaded=true;setProgress(100);setTimeout(()=>{loader.classList.add('hide');},450);requestAnimationFrame(animate);}
function resize(){renderer.setSize(innerWidth,innerHeight);const a=innerWidth/innerHeight;camera.left=-a;camera.right=a;camera.top=1;camera.bottom=-1;camera.updateProjectionMatrix();}
function onPointer(e){if(revealTarget>0.02||reveal>0.02)return;mouse.x=(e.clientX/innerWidth-.5)*2;mouse.y=(.5-e.clientY/innerHeight)*2;lastMove=clock.elapsedTime;}
function toggleReveal(){if(revealTarget<0.5){mouse.set(0,0);revealBtn.textContent='Back to dots';root.classList.add('revealed');setTimeout(()=>{revealTarget=1;},420);}else{revealTarget=0;revealBtn.textContent='Reveal';root.classList.remove('revealed');} }
function animate(){const t=clock.getElapsedTime();uniforms.uTime.value=t;intro=THREE.MathUtils.damp(intro,1,1.65,clock.getDelta());uniforms.uIntro.value=intro;reveal=THREE.MathUtils.damp(reveal,revealTarget,1.15,clock.getDelta());uniforms.uReveal.value=reveal;uniforms.uSweep.value=revealTarget?Math.min(1,reveal*1.08):0;uniforms.uPointer.value.lerp(mouse,0.035);uniforms.uLight.value=1;
 if(points){points.material.uniforms.uTime.value=t;points.material.uniforms.uIntro.value=intro;points.material.uniforms.uReveal.value=reveal;points.material.uniforms.uSweep.value=uniforms.uSweep.value;points.material.uniforms.uPointer.value.copy(uniforms.uPointer.value);points.material.uniforms.uLight.value=1;}
 if(photoPlane){photoPlane.material.uniforms.uReveal.value=reveal;photoPlane.material.uniforms.uTime.value=t;photoPlane.visible=reveal>0.03;}
 if(dust){dust.rotation.y=Math.sin(t*.12)*.06;dust.position.y=Math.sin(t*.17)*.015;}
 if(reveal>0.98){uniforms.uPointer.value.set(0,0);mouse.set(0,0);}
 renderer.render(scene,camera);requestAnimationFrame(animate);}
async function start(){try{const [buf,im]=await Promise.all([loadBuffer(),decodeImage(EMBEDDED.photo||'./assets/portrait-source.png')]);window.__dotsBuffer=buf;photoTexture=makeTexture(im);setProgress(96);init();}catch(e){console.error(e);pct.textContent='!';document.querySelector('.loadlabel').textContent='Asset load failed — run via local server';}}
start();
'''
css=r'''*{box-sizing:border-box}html,body{margin:0;width:100%;height:100%;overflow:hidden;background:#030303;color:#eee;font-family:Arial,sans-serif}#stage{position:fixed;inset:0;background:#030303}#webgl{position:absolute;inset:0;width:100%;height:100%;display:block}.word{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;pointer-events:none;white-space:nowrap;font-family:Impact,'Arial Narrow',sans-serif;font-size:clamp(5rem,19vw,24rem);letter-spacing:-.045em;color:transparent;background:linear-gradient(180deg,#9a9a9a 0%,#535353 42%,#171717 100%);-webkit-background-clip:text;background-clip:text;opacity:.30;transform:scaleX(1.02);mix-blend-mode:screen}.revealed .word{background:linear-gradient(180deg,#a51a2b 0%,#27060b 72%,#080304 100%);-webkit-background-clip:text;background-clip:text;opacity:.34}.word:after{content:'';position:absolute;inset:0;background:radial-gradient(ellipse at center,transparent 18%,#030303 79%);opacity:.65}.grain{position:absolute;inset:-50%;pointer-events:none;opacity:.045;background-image:url("data:image/svg+xml,%3Csvg viewBox='0 0 180 180' xmlns='http://www.w3.org/2000/svg'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='.9' numOctaves='3' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23n)' opacity='.6'/%3E%3C/svg%3E");animation:grain .22s steps(2) infinite}@keyframes grain{0%{transform:translate(0,0)}25%{transform:translate(2%,-1%)}50%{transform:translate(-1%,2%)}75%{transform:translate(1%,1%)}100%{transform:translate(-2%,-1%)}}#reveal{position:absolute;bottom:5.2vh;left:50%;transform:translateX(-50%);z-index:4;border:1px solid rgba(255,255,255,.28);background:rgba(18,18,18,.55);backdrop-filter:blur(14px);color:#eee;padding:12px 27px;border-radius:999px;font-size:11px;letter-spacing:.24em;text-transform:uppercase;cursor:pointer;transition:.3s}#reveal:hover{background:#8f1420;border-color:#c23b49;box-shadow:0 0 32px #8e102c66}#loader{position:absolute;inset:0;z-index:9;background:#030303;display:grid;place-content:center;justify-items:center;gap:18px;transition:opacity .65s,visibility .65s}#loader.hide{opacity:0;visibility:hidden}.ring{--p:0;width:48px;height:48px;border-radius:50%;background:conic-gradient(#a3182b calc(var(--p)*1%),#282020 0);mask:radial-gradient(farthest-side,transparent calc(100% - 2px),#000 calc(100% - 1px));filter:drop-shadow(0 0 9px #9f1c2d88);animation:spin 2.4s linear infinite}@keyframes spin{to{transform:rotate(360deg)}}#pct{font:11px ui-monospace,monospace;letter-spacing:.16em;color:#aaa}.loadlabel{font-size:9px;letter-spacing:.28em;color:#686868;text-transform:uppercase}@media(max-width:700px){.word{font-size:22vw;writing-mode:vertical-rl;opacity:.15}#reveal{bottom:4vh}}
'''
html='''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="theme-color" content="#030303"><title>Developer — Portrait in Dots</title><style>'''+css+'''</style></head><body><main id="stage"><canvas id="webgl"></canvas><div class="word">DEVELOPER</div><div class="grain"></div><button id="reveal">Reveal</button><div id="loader"><div class="ring"></div><div id="pct">0%</div><div class="loadlabel">assembling the portrait</div></div></main><script>window.__EMBEDDED__=@@EMBEDDED_DATA@@;window.__USE_EMBEDDED__=@@EMBEDDED_FLAG@@;</script><script type="module">'''+js.replace('const EMBEDDED=__EMBEDDED__;','const EMBEDDED=window.__EMBEDDED__;')+'''</script></body></html>'''
# project index uses relative assets and no embedded dot buffer; JS fetches ./dots.bin
index=html.replace('@@EMBEDDED_DATA@@','{}').replace('@@EMBEDDED_FLAG@@','false')
(B/'index.html').write_text(index)
# standalone embeds binary and photo in data URL; all project assets in one file. Three.js remains CDN dependency.
dots=base64.b64encode((B/'dots.bin').read_bytes()).decode()
photo=base64.b64encode((A/'portrait-source.png').read_bytes()).decode()
embedded=json.dumps({'dots':dots,'photo':'data:image/png;base64,'+photo},separators=(',',':'))
standalone=html.replace('@@EMBEDDED_DATA@@',embedded).replace('@@EMBEDDED_FLAG@@','true')
(B/'portrait-in-dots-standalone.html').write_text(standalone)
print('html sizes', (B/'index.html').stat().st_size,(B/'portrait-in-dots-standalone.html').stat().st_size)
