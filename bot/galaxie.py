#!/usr/bin/env python3
"""Galaxie -> Gehirn: erzeugt aus dem Obsidian-Vault eine interaktive Seite.
Aufruf:  python3 galaxie.py [VAULT-ORDNER]
Ergebnis: Galaxie.html im Vault (öffnet sich im Browser).
Klick = Galaxie <-> Gehirn, Doppelklick auf einen Stern = Notiz in Obsidian öffnen.
"""
import os, re, sys, json, subprocess

args = [a for a in sys.argv[1:] if not a.startswith("--")]
still = "--still" in sys.argv
vault = os.path.abspath(os.path.expanduser(args[0] if args else "~/Projekte/obsidian-vault"))
if not os.path.isdir(vault):
    sys.exit("FEHLER: Vault nicht gefunden: " + vault)

notes = []
for root, dirs, files in os.walk(vault):
    dirs[:] = [d for d in dirs if not d.startswith(".")]
    for f in files:
        if not f.endswith(".md"):
            continue
        p = os.path.join(root, f)
        txt = open(p, encoding="utf-8", errors="ignore").read()
        rel = os.path.relpath(p, vault)[:-3]
        tags = []
        m = re.search(r"^tags:\s*\[(.*?)\]", txt, re.M)
        if m:
            tags += [t.strip().strip("#\"'") for t in m.group(1).split(",") if t.strip()]
        tags += re.findall(r"(?<![\w/&#])#([A-Za-zÄÖÜäöü][\w/-]*)", txt)
        folder = os.path.dirname(rel).split(os.sep)[0] if os.sep in rel else ""
        topic = (tags[0] if tags else folder) or "allgemein"
        links = [l.strip() for l in re.findall(r"\[\[([^\]|#]+)", txt)]
        notes.append({"name": f[:-3], "path": rel, "topic": topic.lower(), "links": links})

idx = {n["name"]: i for i, n in enumerate(notes)}
data = {
    "vault": os.path.basename(vault),
    "notes": [{"n": n["name"], "p": n["path"], "t": n["topic"],
               "l": sorted({idx[x] for x in n["links"] if x in idx})} for n in notes],
}

HTML = r"""<!DOCTYPE html>
<html lang="de"><head><meta charset="utf-8">
<title>Galaxie &amp; Nervensystem</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
html,body{margin:0;height:100%;background:#010206;overflow:hidden;font-family:-apple-system,Helvetica,Arial,sans-serif;color:#c8d3e6}
canvas{display:block;cursor:pointer}
#hint{position:fixed;top:14px;left:16px;font-size:13px;opacity:.65;line-height:1.5}
#mode{position:fixed;top:14px;right:16px;font-size:15px;font-weight:600;color:#ffd166}
#legend{position:fixed;left:16px;bottom:14px;font-size:13px;line-height:1.7}
#legend i{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:8px}
#tip{position:fixed;pointer-events:none;background:#101426;border:1px solid #3a4a66;border-radius:8px;padding:4px 9px;font-size:13px;display:none}
#load{position:fixed;top:50%;left:50%;transform:translate(-50%,-50%);font-size:15px;opacity:.7}
</style></head><body>
<canvas id="c"></canvas>
<div id="hint">Klick: Galaxie ⇄ Nervensystem<br>Doppelklick auf einen hellen Stern: Notiz in Obsidian öffnen</div>
<div id="mode">Galaxie</div><div id="legend"></div><div id="tip"></div><div id="load">Universum wird berechnet …</div>
<script>
const DATA = __DATA__;
const KNOWN={zentrum:"#FFD166",strategie:"#FF9F43",backtest:"#2ED573",daten:"#1ECBE1",fehler:"#FF4757",werkzeug:"#A55EEA",tagesbericht:"#4DA3FF"};
function hslToHex(h,s,l){s/=100;l/=100;const k=n=>(n+h/30)%12,a=s*Math.min(l,1-l),f=n=>l-a*Math.max(-1,Math.min(k(n)-3,Math.min(9-k(n),1)));
  return "#"+[f(0),f(8),f(4)].map(x=>Math.round(x*255).toString(16).padStart(2,"0")).join("");}
function colorOf(t){if(KNOWN[t])return KNOWN[t];let h=0;for(const ch of t)h=(h*31+ch.charCodeAt(0))%360;return hslToHex(h,80,62);}
const rgbOf=h=>[parseInt(h.slice(1,3),16),parseInt(h.slice(3,5),16),parseInt(h.slice(5,7),16)];
const topics=[...new Set(DATA.notes.map(n=>n.t))].sort();
document.getElementById("legend").innerHTML=topics.map(t=>`<div><i style="background:${colorOf(t)}"></i>${t}</div>`).join("");

let seed=11;const rnd=()=>(seed=(seed*16807)%2147483647)/2147483647;
const gauss=()=>(rnd()+rnd()+rnd()-1.5)/1.5;
const pick=a=>a[Math.floor(rnd()*a.length)];
const smooth=(a,b,x)=>{const t=Math.max(0,Math.min(1,(x-a)/(b-a)));return t*t*(3-2*t);};
function hash(x,y){let h=(Math.imul(x,374761393)+Math.imul(y,668265263))|0;h=Math.imul(h^(h>>>13),1274126177);h^=h>>>16;return (h>>>0)/4294967295;}
function vnoise(x,y){const xi=Math.floor(x),yi=Math.floor(y),xf=x-xi,yf=y-yi,u=xf*xf*(3-2*xf),v=yf*yf*(3-2*yf);
  const a=hash(xi,yi),b=hash(xi+1,yi),c=hash(xi,yi+1),d=hash(xi+1,yi+1);return a+(b-a)*u+(c-a)*v+(a-b-c+d)*u*v;}
function fbm(x,y){let s=0,a=.5,f=1;for(let i=0;i<4;i++){s+=a*vnoise(x*f,y*f);f*=2.03;a*=.5;}return s/.9375;}

/* =================== GALAXIE (pixelgenau) =================== */
const GS=820,gal=document.createElement("canvas");gal.width=gal.height=GS;
const TILT=-0.62,cT=Math.cos(TILT),sT=Math.sin(TILT),INC=0.5,PITCH=3.3;
function galToPix(X,Y){const xr=X,yr=Y*INC;return [GS/2+(xr*cT-yr*sT)*GS/2,GS/2+(xr*sT+yr*cT)*GS/2];}
function buildGalaxy(){
  const g=gal.getContext("2d"),img=g.createImageData(GS,GS),D=img.data;
  for(let j=0;j<GS;j++)for(let i=0;i<GS;i++){
    const x=(i-GS/2)/(GS/2),y=(j-GS/2)/(GS/2);
    const xr=x*cT+y*sT,yr=-x*sT+y*cT,X=xr,Y=yr/INC;
    const r=Math.sqrt(X*X+Y*Y)+1e-4,th=Math.atan2(Y,X);
    const rad=Math.sqrt(x*x+y*y),edge=1-smooth(.7,.98,rad);if(edge<=0)continue;
    const rb=Math.sqrt(xr*xr+(yr/.78)*(yr/.78));
    const n1=fbm(X*5+3,Y*5+7),n2=fbm(X*13+11,Y*13+1),n3=fbm(X*34+5,Y*34+9);
    const ph=th-Math.log(r+.03)*PITCH;
    const arm=Math.pow(.5+.5*Math.cos(2*ph+n1*2.4),1.6);
    const bulge=2.4*Math.exp(-rb/.03)+1.0*Math.exp(-rb/.1);
    const disk=.8*Math.exp(-r/.25)*(.3+1.35*arm)*(.45+1.0*n2)*(.75+.5*n3);
    const halo=.08*Math.exp(-r/.55);
    let dust=Math.pow(.5+.5*Math.cos(2*ph-.95+n1*2.8),4)*(.3+1.3*n3)*(.35+.9*n2);
    dust*=smooth(.04,.14,r)*Math.exp(-r/.55)*(1+.75*Math.tanh(yr*10));
    dust+=.55*Math.exp(-Math.pow((r-.2)/.07,2))*(.5+.8*n3)*(.5+.5*Math.tanh(yr*14));
    dust=Math.min(1,dust*1.9);
    const L=bulge+disk,w=Math.min(1,bulge/(L+1e-6)*1.4);
    const young=Math.min(1,arm*.8);
    let R=L*((.62+.1*young)*(1-w)+1.0*w),G=L*((.72+.08*young)*(1-w)+.86*w),B=L*((1.0)*(1-w)+.68*w);
    R*=1-.72*dust;G*=1-.84*dust;B*=1-.93*dust;
    R+=halo*.5;G+=halo*.6;B+=halo*1.0;R*=edge;G*=edge;B*=edge;
    const k=(i+j*GS)*4;
    D[k]=255*(1-Math.exp(-R*1.7));D[k+1]=255*(1-Math.exp(-G*1.7));D[k+2]=255*(1-Math.exp(-B*1.7));D[k+3]=255;
  }
  g.putImageData(img,0,0);
  g.globalCompositeOperation="lighter";
  // aufgelöste Sterne in den Armen
  for(let k=0;k<2600;k++){let r;do{r=.18-Math.log(rnd())*.22;}while(r>.72);const arm=k%2;
    const th=Math.log(r+.03)*PITCH/1+arm*Math.PI+gauss()*(.35+.2*r);const[p,q]=galToPix(r*Math.cos(th),r*Math.sin(th));
    g.globalAlpha=.12+rnd()*.3;g.fillStyle=rnd()<.7?"#cfe0ff":"#fff2dd";g.fillRect(p,q,rnd()<.92?.8:1.4,rnd()<.92?.8:1.4);}
  // rosa Sternentstehung + blaue Haufen am Staubrand
  for(let k=0;k<420;k++){const r=.12+rnd()*.5,arm=k%2;
    const th=Math.log(r+.03)*PITCH+.48+arm*Math.PI+gauss()*.35;const[p,q]=galToPix(r*Math.cos(th),r*Math.sin(th));
    const pink=rnd()<.6,s=.6+Math.pow(rnd(),3)*3.2;const gr=g.createRadialGradient(p,q,0,p,q,s*2.2);
    gr.addColorStop(0,pink?"rgba(255,130,175,.8)":"rgba(180,205,255,.8)");gr.addColorStop(.35,pink?"rgba(255,60,130,.25)":"rgba(110,150,255,.22)");gr.addColorStop(1,"rgba(0,0,0,0)");
    g.globalAlpha=1;g.fillStyle=gr;g.beginPath();g.arc(p,q,s*2.2,0,6.283);g.fill();}
  g.globalAlpha=1;g.globalCompositeOperation="source-over";
}

/* =================== KÖRPER =================== */
const BW=900,BH=1500,SC=735,PX=SC/490,body=document.createElement("canvas");body.width=BW;body.height=BH;
const BP=(x,y)=>[BW/2+x*SC,BH/2+y*SC];
function seg(px,py,ax,ay,bx,by,ra,rb){const dx=bx-ax,dy=by-ay;let t=((px-ax)*dx+(py-ay)*dy)/(dx*dx+dy*dy);t=t<0?0:t>1?1:t;
  const ex=px-ax-dx*t,ey=py-ay-dy*t;return Math.sqrt(ex*ex+ey*ey)-(ra+(rb-ra)*t);}
function ell(x,y,rx,ry){return (Math.sqrt((x/rx)**2+(y/ry)**2)-1)*Math.min(rx,ry);}
function smin(a,b,k){const h=Math.max(k-Math.abs(a-b),0)/k;return Math.min(a,b)-h*h*k*.25;}
const HAND=[.455,-.075],HD=[.42,.907],HP=[.907,-.42];
const FING=[[-.017,-.2,.055],[-.006,-.07,.066],[.006,.05,.062],[.016,.17,.05]];
function bodySDF(x,y){const ax=Math.abs(x);
  let d=ell(x,y+.872,.069,.088);
  d=smin(d,seg(ax,y,0,-.855,0,-.79,.06,.038),.03);
  d=smin(d,ell(ax-.068,y+.855,.011,.021),.01);
  d=smin(d,seg(ax,y,0,-.79,0,-.68,.034,.046),.035);
  d=smin(d,seg(ax,y,.03,-.705,.15,-.648,.03,.042),.045);
  d=smin(d,ell(ax-.182,y+.6,.048,.062),.035);
  d=smin(d,seg(ax,y,.06,-.6,.065,-.45,.1,.088),.05);
  d=smin(d,seg(ax,y,.1,-.55,.07,-.36,.07,.058),.05);
  d=smin(d,seg(ax,y,0,-.42,0,-.25,.118,.12),.06);
  d=smin(d,seg(ax,y,.04,-.18,.062,-.07,.095,.085),.05);
  d=smin(d,seg(ax,y,.2,-.585,.25,-.48,.042,.042),.03);
  d=smin(d,seg(ax,y,.25,-.48,.305,-.37,.042,.03),.02);
  d=smin(d,seg(ax,y,.305,-.37,.35,-.29,.031,.036),.02);
  d=smin(d,seg(ax,y,.35,-.29,.425,-.15,.036,.02),.02);
  d=smin(d,seg(ax,y,.425,-.15,HAND[0],HAND[1],.021,.027),.015);
  for(const[o,a,L]of FING){const s=[HAND[0]+HP[0]*o,HAND[1]+HP[1]*o],c=Math.cos(a),sn=Math.sin(a),dx=HD[0]*c-HD[1]*sn,dy=HD[0]*sn+HD[1]*c;
    d=smin(d,seg(ax,y,s[0],s[1],s[0]+dx*L,s[1]+dy*L,.0075,.0055),.008);}
  d=smin(d,seg(ax,y,.43,-.125,.476,-.095,.011,.008),.01);
  d=smin(d,seg(ax,y,.078,-.07,.1,.12,.078,.072),.05);
  d=smin(d,seg(ax,y,.1,.12,.105,.33,.072,.046),.04);
  d=smin(d,ell(ax-.105,y-.36,.043,.04),.03);
  d=smin(d,seg(ax,y,.105,.39,.116,.5,.044,.052),.03);
  d=smin(d,seg(ax,y,.116,.5,.112,.83,.052,.023),.04);
  d=smin(d,seg(ax,y,.112,.845,.14,.955,.025,.031),.02);
  return d;}
const MUS=[[.07,-.53,.06,.038,.15,.022],[.032,-.44,.024,.02,0,.011],[.032,-.385,.024,.02,0,.011],[.032,-.33,.022,.02,0,.01],
 [.085,-.3,.025,.06,-.2,.008],[.182,-.6,.04,.05,.3,.022],[.25,-.47,.024,.045,-.46,.016],[.34,-.3,.02,.05,-.46,.012],
 [.1,.1,.045,.11,.05,.024],[.078,.28,.024,.04,0,.01],[.105,.36,.017,.019,0,.012],[.122,.52,.03,.07,.05,.02],
 [.08,-.665,.05,.02,-.4,.01],[.025,-.868,.013,.008,0,-.008],[0,-.845,.008,.02,0,.006],[.036,-.825,.018,.012,0,.004],[.06,-.11,.04,.03,.4,.006]];
function muscle(x,y){const ax=Math.abs(x);let h=0;for(const[mx,my,sx,sy,an,am]of MUS){const dx=ax-mx,dy=y-my,c=Math.cos(an),s=Math.sin(an),u=(dx*c+dy*s)/sx,v=(-dx*s+dy*c)/sy;
  h+=am*Math.exp(-(u*u+v*v));}return h;}
const YEL=[255,205,80],LYEL=[255,230,150],ORG=[255,145,45],RED=[255,55,50],DRED=[220,35,60],BLU=[80,140,255],PNK=[255,110,200],BONE=[190,215,255],CART=[235,225,255];
const nerves=[];
const ARM=[[.2,-.585],[.305,-.37],[.425,-.15],[HAND[0],HAND[1]]];
const LEG=[[.08,-.07],[.105,.36],[.112,.84],[.135,.95]];
function along(P,t,off){let L=0;const ls=[];for(let i=0;i<P.length-1;i++){const l=Math.hypot(P[i+1][0]-P[i][0],P[i+1][1]-P[i][1]);ls.push(l);L+=l;}
  let d=Math.max(0,Math.min(1,t))*L;for(let i=0;i<ls.length;i++){if(d<=ls[i]||i==ls.length-1){const u=Math.min(1,d/ls[i]),a=P[i],b=P[i+1],dx=(b[0]-a[0])/ls[i],dy=(b[1]-a[1])/ls[i];
    return[a[0]+(b[0]-a[0])*u-dy*off,a[1]+(b[1]-a[1])*u+dx*off];}d-=ls[i];}}
function trace(P,t0,t1,offF,n,jit=.002){const o=[];for(let k=0;k<=n;k++){const t=t0+(t1-t0)*k/n,p=along(P,t,offF(t));o.push([p[0]+gauss()*jit,p[1]+gauss()*jit]);}return o;}
function bez(a,c,b,n=14){const o=[];for(let k=0;k<=n;k++){const t=k/n,u=1-t;o.push([u*u*a[0]+2*u*t*c[0]+t*t*b[0],u*u*a[1]+2*u*t*c[1]+t*t*b[1]]);}return o;}
function cub(a,c1,c2,b,n=16){const o=[];for(let k=0;k<=n;k++){const t=k/n,u=1-t;o.push([u*u*u*a[0]+3*u*u*t*c1[0]+3*u*t*t*c2[0]+t*t*t*b[0],u*u*u*a[1]+3*u*u*t*c1[1]+3*u*t*t*c2[1]+t*t*t*b[1]]);}return o;}
const MIR=(P,s)=>P.map(([x,y])=>[s*x,y]);
function mk(w,h){const c=document.createElement("canvas");c.width=w;c.height=h;return c;}
function bloom(dst,src,amt,f){const s=mk(Math.ceil(BW/f),Math.ceil(BH/f)),g=s.getContext("2d");g.drawImage(src,0,0,s.width,s.height);
  const d=dst.getContext("2d");d.save();d.globalCompositeOperation="lighter";d.globalAlpha=amt;d.imageSmoothingEnabled=true;d.drawImage(s,0,0,BW,BH);d.restore();}
function stroke(g,pts,col,w,al){if(pts.length<2)return;g.beginPath();let[p,q]=BP(...pts[0]);g.moveTo(p,q);
  for(let i=1;i<pts.length-1;i++){const[a,b]=BP(...pts[i]),[c,d]=BP(...pts[i+1]);g.quadraticCurveTo(a,b,(a+c)/2,(b+d)/2);}
  [p,q]=BP(...pts[pts.length-1]);g.lineTo(p,q);g.strokeStyle=`rgba(${col},${al})`;g.lineWidth=w*PX;g.stroke();
  if(w>1.1){g.strokeStyle=`rgba(${col.map(v=>Math.min(255,v+80))},${al*.7})`;g.lineWidth=Math.max(.6,w*.35)*PX;g.stroke();}}
const inside=(x,y,m=.003)=>bodySDF(x,y)<-m;
function grow(g,x,y,ang,len,depth,col,w,al,save){const pts=[[x,y]];const n=4;
  for(let s=0;s<n;s++){ang+=gauss()*.32;x+=Math.cos(ang)*len/n;y+=Math.sin(ang)*len/n;if(!inside(x,y))break;pts.push([x,y]);}
  stroke(g,pts,col,w,al);if(save&&pts.length>3)nerves.push(pts);
  if(depth>0&&pts.length>2){const e=pts[pts.length-1],m=pts[Math.floor(pts.length/2)];
    grow(g,e[0],e[1],ang+.35+rnd()*.45,len*.66,depth-1,col,w*.72,al*.92,save&&depth>2);
    grow(g,e[0],e[1],ang-.35-rnd()*.45,len*.66,depth-1,col,w*.72,al*.92,save&&depth>2);
    if(rnd()<.5)grow(g,m[0],m[1],ang+(rnd()<.5?1:-1)*(.7+rnd()*.5),len*.5,depth-1,col,w*.65,al*.85,false);}}
function branches(g,path,count,len,depth,col,w,al,save){for(let c=0;c<count;c++){const i=Math.floor(rnd()*(path.length-1)),t=rnd();
    const a=path[i],b=path[i+1],x=a[0]+(b[0]-a[0])*t,y=a[1]+(b[1]-a[1])*t,base=Math.atan2(b[1]-a[1],b[0]-a[0]);
    grow(g,x,y,base+(rnd()<.5?1:-1)*(.45+rnd()*.75),len*(.6+rnd()*.7),depth,Array.isArray(col[0])?pick(col):col,w,al,save);}}
const RW=[.062,.085,.1,.112,.122,.128,.132,.133,.13,.124,.112,.095];
function rib(i,s,dy=0){const yv=-.655+i*.0295+dy,w=RW[i],post=[];
  for(let u=0;u<=1.001;u+=.1)post.push([s*(.016+(w-.016)*Math.sin(u*Math.PI/2)),yv+.014*u-.01*Math.sin(u*Math.PI)]);
  const L=[s*w,yv+.014];let ant,cart=[];
  if(i<7){const E=[s*.021,-.62+.025*i+dy],all=cub(L,[s*w*1.04,L[1]+.05],[s*w*.55,E[1]+.045],E,22);ant=all.slice(0,15);cart=all.slice(14);}
  else if(i<10){const E=[s*(.035+(i-7)*.028),-.452+(i-7)*.03+dy],all=cub(L,[s*w*1.03,L[1]+.05],[s*w*.75,E[1]+.04],E,20);ant=all.slice(0,13);cart=all.slice(12);
    cart=cart.concat(bez(E,[s*(.03+(i-7)*.02),E[1]-.01],[s*.03,-.452+dy],5));}
  else ant=bez(L,[s*w*1.02,L[1]+.04],[s*w*.86,L[1]+.06],8);
  return{post,ant,cart};}
function bone(g,a,b,ra,rb,col,al){const dx=b[0]-a[0],dy=b[1]-a[1],l=Math.hypot(dx,dy),nx=-dy/l,ny=dx/l;
  const mid=(t,r)=>[a[0]+dx*t+nx*r,a[1]+dy*t+ny*r];
  [1,-1].forEach(sd=>stroke(g,[mid(0,sd*ra*1.6),mid(.12,sd*ra),mid(.5,sd*(ra+rb)*.45),mid(.88,sd*rb),mid(1,sd*rb*1.6)],col,1.4,al));
  [a,b].forEach((p,k)=>{const r=(k?rb:ra)*1.7,[c1,c2]=BP(...p);g.beginPath();g.arc(c1,c2,r*SC,0,6.283);g.strokeStyle=`rgba(${col},${al*.8})`;g.lineWidth=1.2*PX;g.stroke();});
  stroke(g,[mid(.1,0),mid(.9,0)],col,3,al*.18);}
function buildBody(){
  const g=body.getContext("2d");g.fillStyle="#000";g.fillRect(0,0,BW,BH);
  const LB=mk(BW,BH),LN=mk(BW,BH),LV=mk(BW,BH),gb=LB.getContext("2d"),gn=LN.getContext("2d"),gv=LV.getContext("2d");
  [gb,gn,gv].forEach(c=>{c.lineCap="round";c.lineJoin="round";c.globalCompositeOperation="lighter";});
  /* ---- Skelett ---- */
  const ov=(cx0,cy0,rx,ry,col,al,w=1.3)=>{const[p,q]=BP(cx0,cy0);gb.beginPath();gb.ellipse(p,q,rx*SC,ry*SC,0,0,6.283);gb.strokeStyle=`rgba(${col},${al})`;gb.lineWidth=w*PX;gb.stroke();};
  ov(0,-.874,.064,.081,BONE,.35,1.6);ov(.024,-.862,.015,.012,BONE,.4);ov(-.024,-.862,.015,.012,BONE,.4);
  stroke(gb,[[-.006,-.852],[0,-.836],[.006,-.852]],BONE,1,.35);
  stroke(gb,cub([-.058,-.85],[-.055,-.8],[-.025,-.786],[0,-.786]),BONE,1.4,.35);stroke(gb,cub([.058,-.85],[.055,-.8],[.025,-.786],[0,-.786]),BONE,1.4,.35);
  stroke(gb,[[-.022,-.818],[.022,-.818]],BONE,1,.3);
  for(let k=0;k<25;k++){const y=-.785+k*.0268,w=k<7?.011:(k<19?.014:.019);ov(0,y,w,.0105,BONE,.32,1.1);
    stroke(gb,[[-w,y],[-w-.012,y+.002]],BONE,1,.22);stroke(gb,[[w,y],[w+.012,y+.002]],BONE,1,.22);}
  stroke(gb,[[-.04,-.13],[0,-.07],[.04,-.13]],BONE,1.4,.3);
  for(let i=0;i<12;i++)[1,-1].forEach(s=>{const r=rib(i,s);stroke(gb,r.post,PNK,3.2,.22);stroke(gb,r.ant,PNK,3.6,.55);stroke(gb,r.ant,[255,190,235],1,.6);
    if(r.cart.length)stroke(gb,r.cart,CART,2.6,.35);});
  stroke(gb,[[-.022,-.628],[.022,-.628],[.017,-.588],[-.017,-.588],[-.022,-.628]],PNK,1.6,.5);
  stroke(gb,[[-.015,-.586],[-.013,-.468],[0,-.448],[.013,-.468],[.015,-.586]],PNK,1.6,.5);
  [1,-1].forEach(s=>{const M=P=>MIR(P,s);
    stroke(gb,M(cub([.022,-.64],[.07,-.655],[.12,-.615],[.175,-.628])),BONE,3,.45);
    stroke(gb,M([[.12,-.635],[.188,-.605],[.115,-.48],[.1,-.6],[.12,-.635]]),BONE,1.2,.18);
    bone(gb,[s*.192,-.592],[s*.3,-.375],.016,.014,BONE,.32);
    bone(gb,[s*.303,-.37],[s*.418,-.155],.007,.008,BONE,.28);bone(gb,[s*.31,-.38],[s*.43,-.16],.006,.006,BONE,.22);
    for(const[o,a,L]of FING){const st=[HAND[0]+HP[0]*o,HAND[1]+HP[1]*o],c=Math.cos(a),sn=Math.sin(a),dx=HD[0]*c-HD[1]*sn,dy=HD[0]*sn+HD[1]*c;
      const b0=[HAND[0]-HD[0]*.045+HP[0]*o*.6,HAND[1]-HD[1]*.045+HP[1]*o*.6];stroke(gb,M([b0,st]),BONE,1.6,.35);
      stroke(gb,M([st,[st[0]+dx*L*.45,st[1]+dy*L*.45]]),BONE,1.4,.35);stroke(gb,M([[st[0]+dx*L*.5,st[1]+dy*L*.5],[st[0]+dx*L*.92,st[1]+dy*L*.92]]),BONE,1.2,.35);}
    stroke(gb,M([[.432,-.128],[.47,-.1]]),BONE,1.4,.3);
    stroke(gb,M(cub([.03,-.15],[.07,-.22],[.15,-.19],[.145,-.12])),BONE,2.2,.4);
    stroke(gb,M(cub([.145,-.12],[.13,-.09],[.1,-.08],[.088,-.065])),BONE,1.6,.35);
    stroke(gb,M(cub([.04,-.13],[.06,-.1],[.06,-.07],[.088,-.065])),BONE,1.2,.3);
    stroke(gb,M(cub([.088,-.05],[.06,-.02],[.03,-.02],[.012,-.03])),BONE,1.8,.38);
    ov(s*.055,-.042,.02,.015,BONE,.3);
    ov(s*.086,-.065,.019,.019,BONE,.4,1.4);
    stroke(gb,M([[.093,-.063],[.128,-.055],[.132,-.035]]),BONE,1.6,.35);
    bone(gb,[s*.118,-.035],[s*.1,.335],.013,.022,BONE,.32);
    ov(s*.105,.36,.016,.018,BONE,.42,1.4);
    bone(gb,[s*.1,.385],[s*.107,.83],.015,.012,BONE,.3);bone(gb,[s*.127,.4],[s*.123,.825],.005,.006,BONE,.22);
    for(let t=0;t<5;t++)stroke(gb,M([[.11+t*.005,.87],[.11+t*.009,.93],[.112+t*.011,.955]]),BONE,1.2,.3);
  });
  /* ---- Gehirn & Kopfnerven ---- */
  const bg=gn.createRadialGradient(...BP(0,-.88),0,...BP(0,-.88),.07*SC);bg.addColorStop(0,"rgba(255,200,90,.25)");bg.addColorStop(1,"rgba(255,150,40,0)");
  gn.fillStyle=bg;gn.beginPath();gn.arc(...BP(0,-.88),.07*SC,0,6.283);gn.fill();
  for(let k=0;k<320;k++){let x=gauss()*.048,y=-.89+gauss()*.04,a=rnd()*6.28;const P=[[x,y]];
    for(let s=0;s<12;s++){a+=gauss()*1.1;x+=Math.cos(a)*.0055;y+=Math.sin(a)*.0055;if((x/.06)**2+((y+.888)/.07)**2>1)break;P.push([x,y]);}
    stroke(gn,P,pick([YEL,ORG,LYEL]),.7,.3);}
  stroke(gn,[[0,-.93],[0,-.82]],LYEL,.8,.4);
  for(let k=0;k<30;k++){const P=bez([-.03+k*.002,-.83],[0,-.815-k*.0003],[.03-k*.002,-.83],8);stroke(gn,P,ORG,.6,.35);}
  [1,-1].forEach(s=>{const M=P=>MIR(P,s);
    for(let k=0;k<6;k++){const P=M(cub([.06,-.845],[.05,-.85+k*.012],[.03,-.86+k*.018],[.012+k*.004,-.88+k*.02]));stroke(gn,P,YEL,1,.7);nerves.push(P);branches(gn,P,3,.015,2,[YEL,LYEL],.6,.6,false);}
    for(const e of[[.02,-.94],[.035,-.85],[.03,-.81]]){const P=M(bez([.025,-.875],[.04,(e[1]-.875)/2],e,8));stroke(gn,P,ORG,1,.65);branches(gn,P,3,.015,2,ORG,.5,.55,false);}
  });
  /* ---- Rückenmark & Spinalnerven ---- */
  const spine=trace([[0,-.82],[0,-.15]],0,1,()=>0,40,0);stroke(gn,spine,YEL,4.5,.95);nerves.push(spine);
  for(let k=0;k<26;k++){const P=bez([-.003+k*.0003,-.16],[gauss()*.01,-.12],[(k-13)*.004,-.07],6);stroke(gn,P,LYEL,.7,.5);}
  for(let k=0;k<31;k++){const y=-.79+k*.021;[1,-1].forEach(s=>{
    if(y>-.64&&y<-.33){const i=Math.round((y+.655)/.0295);if(i<12){const r=rib(i,s,.01);const P=r.post.concat(r.ant).concat(r.cart);stroke(gn,P,YEL,1.1,.75);nerves.push(P);branches(gn,P,5,.022,2,[YEL,ORG,LYEL],.45,.4,false);}}
    else grow(gn,s*.012,y,s>0?.15+gauss()*.4:Math.PI-.15+gauss()*.4,.045,2,pick([YEL,ORG]),.9,.55,true);});}
  /* ---- Arme ---- */
  [1,-1].forEach(s=>{const M=P=>MIR(P,s);
    for(let r=0;r<5;r++){const P=M(cub([.012,-.75+r*.022],[.07,-.7+r*.012],[.13,-.64+r*.006],[.19,-.588]));stroke(gn,P,YEL,1.6,.8);nerves.push(P);}
    for(let k=0;k<8;k++)stroke(gn,M(cub([.06,-.69+k*.006],[.1,-.66+gauss()*.01],[.14,-.63+gauss()*.01],[.19,-.59])),LYEL,.7,.5);
    const med=M(trace(ARM,0,1,t=>.004,50)),uln=M(trace(ARM,0,.96,t=>.02+.01*Math.exp(-(((t-.42)/.06)**2)),50)),
      rad=M(trace(ARM,0,.92,t=>-.012-.012*Math.sin(Math.min(1,t/.45)*Math.PI),50)),mc=M(trace(ARM,.02,.45,t=>-.01,15));
    const ax=M(cub([.19,-.59],[.2,-.62],[.17,-.63],[.16,-.6]));
    [[med,2.4],[uln,2],[rad,2],[mc,1.3],[ax,1.3]].forEach(([P,w])=>{stroke(gn,P,YEL,w,.9);nerves.push(P);branches(gn,P,Math.round(14*w/2),.05,3,[YEL,ORG,LYEL],w*.35,.45,true);});
    for(const[o,a,L]of FING){const st=[HAND[0]+HP[0]*o,HAND[1]+HP[1]*o],c=Math.cos(a),sn=Math.sin(a),dx=HD[0]*c-HD[1]*sn,dy=HD[0]*sn+HD[1]*c;
      [-.0035,.0035].forEach(f=>{const P=M([[HAND[0]-HD[0]*.04,HAND[1]-HD[1]*.04],[st[0]+HP[0]*f,st[1]+HP[1]*f],[st[0]+dx*L*.95+HP[0]*f,st[1]+dy*L*.95+HP[1]*f]]);stroke(gn,P,YEL,.8,.85);nerves.push(P);});}
    stroke(gn,M([[.425,-.14],[.45,-.11],[.474,-.096]]),YEL,.8,.85);
    const art=M(trace(ARM,0,.98,t=>.009,40)),cep=M(trace(ARM,0,.95,t=>-.03+.005*Math.sin(t*9),40)),bas=M(trace(ARM,.15,.95,t=>.033,40));
    stroke(gv,M(cub([-.01,-.6],[.02,-.66],[.1,-.63],[.2,-.585])),RED,2.4,.85);stroke(gv,art,RED,2,.85);branches(gv,art,14,.045,2,[RED,DRED],.7,.55,false);
    stroke(gv,cep,BLU,1.8,.75);stroke(gv,bas,BLU,1.8,.75);branches(gv,cep,16,.04,2,BLU,.7,.6,false);branches(gv,bas,16,.04,2,BLU,.7,.6,false);
  /* ---- Beine ---- */
    for(let r=0;r<5;r++){const P=M(cub([.01,-.3+r*.03],[.04,-.2+r*.02],[.05,-.12],[.07,-.07]));stroke(gn,P,YEL,1.4,.75);nerves.push(P);}
    const sci=M(trace(LEG,0,.45,t=>0,30)),tib=M(trace(LEG,.43,1,t=>.006,35)),per=M(trace(LEG,.43,.96,t=>-.01-.018*Math.sin(Math.min(1,(t-.43)/.12)*Math.PI/2),35));
    const fem=M(cub([.05,-.14],[.07,-.09],[.09,-.06],[.095,-.02]));stroke(gn,fem,YEL,2,.9);nerves.push(fem);
    for(let f=0;f<9;f++){const P=M(trace(LEG,.06,.3+rnd()*.1,t=>(f-4)*.006*(1+t*1.5),18));stroke(gn,P,YEL,.9,.6);nerves.push(P);branches(gn,P,4,.035,2,[YEL,ORG,LYEL],.45,.4,false);}
    const sap=M(trace(LEG,.2,.97,t=>.035,40));
    [[sci,3],[tib,2.3],[per,2],[sap,1.2]].forEach(([P,w])=>{stroke(gn,P,YEL,w,.9);nerves.push(P);branches(gn,P,Math.round(15*w/2),.055,3,[YEL,ORG,LYEL],w*.32,.45,true);});
    for(let t=0;t<5;t++){const P=M([[.112,.84],[.112+t*.006,.9],[.11+t*.012,.955]]);stroke(gn,P,YEL,.8,.85);}
    const fa=M(trace(LEG,0,.98,t=>.014,45)),fv=M(trace(LEG,0,.98,t=>.022,45)),gsv=M(trace(LEG,.05,.97,t=>.045,45));
    stroke(gv,M(cub([-.005,-.3],[0,-.2],[.04,-.12],[.08,-.07])),RED,2.6,.85);stroke(gv,fa,RED,2.1,.85);branches(gv,fa,16,.045,2,[RED,DRED],.7,.55,false);
    stroke(gv,fv,BLU,2,.7);stroke(gv,gsv,BLU,1.6,.7);branches(gv,gsv,18,.045,2,BLU,.7,.6,false);
    stroke(gv,M(cub([-.01,-.5],[.0,-.62],[.025,-.7],[.03,-.81])),RED,2,.8);stroke(gv,M(cub([.0,-.5],[.03,-.6],[.045,-.7],[.045,-.8])),BLU,2,.7);
  });
  stroke(gv,cub([-.01,-.5],[-.03,-.58],[.02,-.6],[.0,-.48]),RED,4,.8);stroke(gv,[[-.005,-.48],[-.008,-.3],[0,-.17]],RED,3.6,.85);
  stroke(gv,[[.012,-.17],[.014,-.32],[.012,-.48]],BLU,3.4,.7);
  for(let k=0;k<30;k++)grow(gn,gauss()*.03,-.3+rnd()*.25,rnd()*6.28,.04+rnd()*.04,2,pick([YEL,ORG,LYEL]),.7,.45,false);
  /* ---- Zusammensetzen ---- */
  bloom(body,LB,.45,6);g.save();g.globalCompositeOperation="lighter";g.drawImage(LB,0,0);g.restore();
  bloom(body,LV,.3,5);g.save();g.globalCompositeOperation="lighter";g.drawImage(LV,0,0);g.restore();
  bloom(body,LN,.35,4);bloom(body,LN,.3,12);g.save();g.globalCompositeOperation="lighter";g.drawImage(LN,0,0);g.restore();
}

/* =================== TEILCHEN =================== */
function sample(cv,n,minL){const d=cv.getContext("2d").getImageData(0,0,cv.width,cv.height).data,out=[];let tries=0;
  while(out.length<n&&tries<n*400){tries++;const i=Math.floor(rnd()*cv.width),j=Math.floor(rnd()*cv.height),k=(i+j*cv.width)*4;
    const L=Math.max(d[k],d[k+1],d[k+2])/255;if(L>minL&&rnd()<L*L)out.push({x:i/cv.width,y:j/cv.height,c:[d[k],d[k+1],d[k+2]]});}
  return out;}
let parts=[],notePts=[];
const ANCH=[[0,-.875],[-.03,-.47],[0,-.3],[0,-.12],[.455,-.075],[-.455,-.075],[.21,-.57],[-.21,-.57],[.1,.2],[-.1,.2],[.13,.94],[-.13,.94],[.31,-.37],[-.31,-.37],[.11,.55],[-.11,.55],[0,-.62]];
function buildParticles(){
  const N=5200,gs=sample(gal,N,.12),bs=sample(body,N,.18);
  gs.sort((a,b)=>Math.hypot(a.x-.5,a.y-.5)-Math.hypot(b.x-.5,b.y-.5));
  bs.sort((a,b)=>Math.hypot(a.x-.5,(a.y-.27)*.6)-Math.hypot(b.x-.5,(b.y-.27)*.6));
  const n=Math.min(gs.length,bs.length);
  for(let i=0;i<n;i++)parts.push({gx:gs[i].x,gy:gs[i].y,gc:gs[i].c,bx:bs[i].x,by:bs[i].y,bc:bs[i].c,s:.7+rnd()*1.3,sw:(.6+rnd()*.8)*(rnd()<.85?1:-1),ph:rnd()*6.28});
  const armPts=gs.filter(p=>{const r=Math.hypot(p.x-.5,p.y-.5);return r>.12&&r<.36;});
  DATA.notes.forEach((nt,i)=>{const a=armPts.length?armPts[Math.floor(rnd()*armPts.length)]:{x:.5+gauss()*.2,y:.5+gauss()*.1};a.x+=gauss()*.01;a.y+=gauss()*.01;
    const bq=bs[Math.floor(rnd()*bs.length)],bx=bq.x*BW,by=bq.y*BH;
    notePts.push({note:i,gx:a.x,gy:a.y,bx:bx/BW,by:by/BH,c:rgbOf(colorOf(nt.t)),s:(DATA.notes.length>40?1.6:2.6)+Math.min(nt.l.length,6)*.25,ph:rnd()*6.28,sw:.25});});
}

/* =================== ANZEIGE =================== */
const cv=document.getElementById("c"),cx=cv.getContext("2d"),bgc=document.createElement("canvas");
let W,H,DPR=window.devicePixelRatio||1,gsz,bw,bh;
function fit(){W=innerWidth;H=innerHeight;cv.width=W*DPR;cv.height=H*DPR;cv.style.width=W+"px";cv.style.height=H+"px";
  gsz=Math.min(W*1.05,H*1.45);bh=H*.95;bw=bh*BW/BH;if(bw>W*.95){bw=W*.95;bh=bw*BH/BW;}
  bgc.width=W;bgc.height=H;const b=bgc.getContext("2d");const gr=b.createRadialGradient(W/2,H/2,0,W/2,H/2,Math.max(W,H)*.75);
  gr.addColorStop(0,"#060914");gr.addColorStop(1,"#010206");b.fillStyle=gr;b.fillRect(0,0,W,H);
  let s2=5;const r2=()=>(s2=(s2*16807)%2147483647)/2147483647;
  for(let i=0;i<(W*H)/2500;i++){const big=r2()<.04;b.globalAlpha=.2+r2()*.6;b.fillStyle=r2()<.7?"#d8e2ff":"#fff0d8";b.fillRect(r2()*W,r2()*H,big?1.8:1,big?1.8:1);}}
const twk=[];for(let i=0;i<70;i++)twk.push({x:rnd(),y:rnd(),ph:rnd()*6.28,s:1+rnd()*1.2});
const pulses=[];let galImg=null,bodyImg=null,bgImg=null;
function toImg(c,cb){try{const im=new Image();im.onload=()=>cb(im);im.src=c.toDataURL();}catch(e){}}
let target=0,m=0,time=0,mouse=null,ready=false;
cv.addEventListener("click",()=>{if(!ready)return;target=target?0:1;document.getElementById("mode").textContent=target?"Nervensystem":"Galaxie";});
cv.addEventListener("mousemove",e=>{mouse=[e.clientX,e.clientY];});
cv.addEventListener("mouseleave",()=>{mouse=null;});
cv.addEventListener("dblclick",e=>{const h=hit(e.clientX,e.clientY);if(h){const n=DATA.notes[h.note];
  location.href="obsidian://open?vault="+encodeURIComponent(DATA.vault)+"&file="+encodeURIComponent(n.p);}});
function hit(mx,my){let best=null,bd=16;notePts.forEach(p=>{const d=Math.hypot(p.px-mx,p.py-my);if(d<bd){bd=d;best=p;}});return best;}
const ease=t=>t<.5?2*t*t:1-Math.pow(-2*t+2,2)/2;
function place(p,e,sp){const gx=W/2+(p.gx-.5)*gsz,gy=H/2+(p.gy-.5)*gsz,bx=W/2+(p.bx-.5)*bw,by=H/2+(p.by-.5)*bh;
  let x=gx+(bx-gx)*e,y=gy+(by-gy)*e;const a=sp*p.sw*1.4,dx=x-W/2,dy=y-H/2;p.px=W/2+dx*Math.cos(a)-dy*Math.sin(a);p.py=H/2+dx*Math.sin(a)+dy*Math.cos(a);}
function frame(){
  time+=.016;m+=(target-m)*.028;if(Math.abs(target-m)<.001)m=target;const e=ease(m),sp=Math.sin(Math.PI*e);
  cx.setTransform(DPR,0,0,DPR,0,0);cx.globalCompositeOperation="source-over";cx.globalAlpha=1;cx.fillStyle="#020309";cx.fillRect(0,0,W,H);cx.drawImage(bgImg||bgc,0,0,W,H);
  cx.globalCompositeOperation="lighter";
  twk.forEach(t=>{cx.globalAlpha=.6*Math.max(0,Math.sin(time*.9+t.ph))**3;cx.fillStyle="#e6eeff";cx.fillRect(t.x*W,t.y*H,t.s,t.s);});
  if(!ready){requestAnimationFrame(frame);return;}
  const ga=1-smooth(0,.38,e),ba=smooth(.62,1,e);
  if(ga>0){const z=gsz*(1+.012*Math.sin(time*.25)+.15*e);cx.globalAlpha=ga;cx.save();cx.translate(W/2,H/2);cx.rotate(time*.004);
    cx.drawImage(galImg||gal,-z/2,-z/2,z,z);cx.restore();}
  if(ba>0){cx.globalAlpha=ba;cx.drawImage(bodyImg||body,W/2-bw/2,H/2-bh/2,bw,bh);
    // Herzschlag
    const beat=Math.pow(Math.max(0,Math.sin(time*7)),12)+.6*Math.pow(Math.max(0,Math.sin(time*7-.9)),12);
    const hx=W/2+(BP(-.03,-.47)[0]/BW-.5)*bw,hy=H/2+(BP(-.03,-.47)[1]/BH-.5)*bh,hr=bh*.03*(1+.25*beat);
    const hg=cx.createRadialGradient(hx,hy,0,hx,hy,hr*2);hg.addColorStop(0,"rgba(255,120,200,.95)");hg.addColorStop(.4,"rgba(255,50,120,.5)");hg.addColorStop(1,"rgba(255,0,80,0)");
    cx.globalAlpha=ba*(.6+.4*beat);cx.fillStyle=hg;cx.beginPath();cx.arc(hx,hy,hr*2,0,6.283);cx.fill();
    // Nervenimpulse
    while(pulses.length<90)pulses.push({p:pick(nerves),t:0,v:.006+rnd()*.012});
    pulses.forEach((u,i)=>{u.t+=u.v;if(u.t>=1){pulses[i]={p:pick(nerves),t:0,v:.006+rnd()*.012};return;}
      const P=u.p,f=u.t*(P.length-1),k=Math.floor(f),r=f-k,a=P[k],b=P[Math.min(k+1,P.length-1)];
      const[q1,q2]=BP(a[0]+(b[0]-a[0])*r,a[1]+(b[1]-a[1])*r),x=W/2+(q1/BW-.5)*bw,y=H/2+(q2/BH-.5)*bh;
      const pg=cx.createRadialGradient(x,y,0,x,y,6);pg.addColorStop(0,"rgba(255,250,220,1)");pg.addColorStop(1,"rgba(255,200,80,0)");
      cx.globalAlpha=ba*Math.sin(Math.PI*u.t);cx.fillStyle=pg;cx.beginPath();cx.arc(x,y,6,0,6.283);cx.fill();});}
  // fliegende Sterne
  const vis=Math.min(1,sp*2.4);
  if(vis>.01){parts.forEach(p=>{place(p,e,sp);const c0=p.gc,c1=p.bc;
    cx.globalAlpha=vis*(.55+.45*Math.sin(time*3+p.ph));cx.fillStyle=`rgb(${c0[0]+(c1[0]-c0[0])*e|0},${c0[1]+(c1[1]-c0[1])*e|0},${c0[2]+(c1[2]-c0[2])*e|0})`;
    cx.fillRect(p.px-p.s/2,p.py-p.s/2,p.s,p.s);});}
  // Notizen
  notePts.forEach(p=>place(p,e,sp));
  cx.lineWidth=1;DATA.notes.forEach((n,a)=>n.l.forEach(b=>{const pa=notePts[a],pb=notePts[b];if(!pa||!pb)return;
    cx.strokeStyle=`rgb(${pa.c})`;cx.globalAlpha=(DATA.notes.length>40?.06:.15)+.2*e;cx.beginPath();cx.moveTo(pa.px,pa.py);cx.lineTo(pb.px,pb.py);cx.stroke();}));
  notePts.forEach(p=>{const pul=.85+.15*Math.sin(time*2.4+p.ph),r=p.s*pul;
    const gg=cx.createRadialGradient(p.px,p.py,0,p.px,p.py,r*2.6);gg.addColorStop(0,`rgba(${p.c},.9)`);gg.addColorStop(.3,`rgba(${p.c},.28)`);gg.addColorStop(1,`rgba(${p.c},0)`);
    cx.globalAlpha=.8;cx.fillStyle=gg;cx.beginPath();cx.arc(p.px,p.py,r*2.6,0,6.283);cx.fill();
    cx.fillStyle=`rgb(${p.c.map(v=>Math.min(255,v+70))})`;cx.globalAlpha=.95;cx.beginPath();cx.arc(p.px,p.py,Math.max(1,r*.32),0,6.283);cx.fill();});
  cx.globalAlpha=1;
  const tip=document.getElementById("tip"),h=mouse?hit(mouse[0],mouse[1]):null;
  if(h){tip.style.display="block";tip.textContent=DATA.notes[h.note].n;tip.style.left=mouse[0]+14+"px";tip.style.top=mouse[1]+14+"px";}else tip.style.display="none";
  requestAnimationFrame(frame);
}
fit();addEventListener("resize",fit);frame();
setInterval(()=>{if(ready&&target===0&&!mouse)location.reload();},300000);
setTimeout(()=>{try{buildGalaxy();buildBody();buildParticles();toImg(gal,i=>galImg=i);toImg(body,i=>bodyImg=i);toImg(bgc,i=>bgImg=i);ready=true;
  const px=gal.getContext("2d").getImageData(GS/2-2,GS/2-2,4,4).data;let sum=0;for(const v of px)sum+=v;
  document.getElementById("load").style.display=sum<200?"block":"none";
  if(sum<200)document.getElementById("load").textContent="Dein Browser blockiert die Grafik (z. B. Brave Shields). Bitte in Safari oder Chrome öffnen.";
 }catch(err){document.getElementById("load").textContent="Fehler: "+err.message+" – bitte in Safari oder Chrome öffnen.";}},50);
</script></body></html>
"""

out = os.path.join(vault, "Galaxie.html")
neu = HTML.replace("__DATA__", json.dumps(data, ensure_ascii=False))
alt = open(out, encoding="utf-8").read() if os.path.exists(out) else None
if alt == neu:
    print("Unverändert: %d Notizen" % len(notes))
    sys.exit(0)
with open(out, "w", encoding="utf-8") as f:
    f.write(neu)

print("Fertig: %d Notizen, Datei: %s" % (len(notes), out))
if sys.platform == "darwin" and not still:
    if subprocess.run(["open", "-a", "Safari", out]).returncode != 0:
        subprocess.run(["open", out])
