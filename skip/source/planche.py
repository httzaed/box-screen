"""EXR -> les deux planches grises de skip/ (corps.webp, tete.webp) + les reperes de l aureole"""
import numpy as np,cv2,json,os,sys,OpenEXR
O='o/piece/'; D='../'; os.makedirs(D,exist_ok=True); geo=json.load(open(O+'geo.json')); MAX=3
def lire(n):
    f=O+n+'.exr'
    if not os.path.exists(f): return None
    c=OpenEXR.File(f).channels(); k=list(c)[0]; a=c[k].pixels if len(c)==1 else np.stack([c[q].pixels for q in 'RGBA'],-1); return np.ascontiguousarray(a).astype(np.float32)
def Y(a): return a[:,:,0]*.30+a[:,:,1]*.45+a[:,:,2]*.25
def enc(x): return (np.clip(x/MAX,0,1)**(1/2.2)*255+.5).astype(np.uint8)
def plein(x,a):   # sous les bords transparents : la couleur du bord, pas du noir
    k=np.clip(a,0,1); v=x/np.maximum(k,.04); f=(k>.5).astype(np.float32); b=cv2.GaussianBlur(v*f,(0,0),2)/np.maximum(cv2.GaussianBlur(f,(0,0),2),1e-3); return np.where(k>.12,v,np.where(k>0,b,0))
def halo(x,s,g):  # un peu de lumiere autour de ce qui brille
    h=np.clip(x-.5,0,4); return x+sum(cv2.GaussianBlur(h,(0,0),q)*g/(i+1) for i,q in enumerate(s))
def lumi(a): return np.max(a[:,:,:3],2) if a is not None else None
def couches(pre,lum,bloom):
    b=lire(pre+'base'); al=b[:,:,3]; r=[enc(plein(Y(b),al))]
    for k in('piece','feu'): r.append(enc(plein(Y(lire(pre+k)),al)))
    L=np.zeros_like(al) if lum is None else halo(lum,*bloom); r.append(enc(L)); r.append((np.clip(al,0,1)*255+.5).astype(np.uint8)); return r
CW,CH=geo['corps']['w'],geo['corps']['h']; AW,AH=geo['aur']['w'],geo['aur']['h']; TW,TH=geo['tete']['w'],geo['tete']['h']; print('corps',CW,CH,'aur',AW,AH,'tete',TW,TH)
c=couches('c_',lumi(lire('c_lum')),((2,6,18),.55))
cm=lire('c_cape')
if cm is not None:
    k=np.clip(cm[:,:,3],0,1)*(1-.62)+(1-np.clip(cm[:,:,3],0,1)); fe=c[2].astype(np.float32)/255; c[2]=(np.clip((fe**2.2)*k,0,1)**(1/2.2)*255+.5).astype(np.uint8); a=couches('a_',lumi(lire('a_lum')),((1.5,4),.5)); P=np.zeros((CH*5,CW+AW),np.uint8)
for n in range(5): P[n*CH:(n+1)*CH,:CW]=c[n]; P[n*CH:n*CH+AH,CW:]=a[n]
cv2.imwrite(D+'corps.webp',P,[cv2.IMWRITE_WEBP_QUALITY,93])
T=np.zeros((TH*24,TW*14),np.uint8); dispo=[(j,i) for j in range(4) for i in range(14) if os.path.exists(f'{O}h_{j}_{i}_yeux.exr')]
for j in range(4):
    for i in range(14):
        q=(j,i) if (j,i) in dispo else min(dispo,key=lambda d:abs(d[1]-i)+2*abs(d[0]-j)); pre='h_%d_%d_'%q
        tout=lumi(lire(pre+'yeux')); oe=lire(pre+'oeil'); oe=lumi(oe) if oe is not None else tout*0+tout; reste=np.clip(tout-oe,0,None)
        r=couches(pre,reste,((1.2,3),.4))+[enc(halo(oe,(1.3,4,9),.9))]
        for n in range(6): T[(n*4+j)*TH:(n*4+j+1)*TH,i*TW:(i+1)*TW]=r[n]
cv2.imwrite(D+'tete.webp',T,[cv2.IMWRITE_WEBP_QUALITY,90]); print(len(dispo),'tetes',{f:os.path.getsize(D+f) for f in os.listdir(D)})
an=np.array(geo['anneau']); C=an.mean(0); t=np.arange(72)/72*2*np.pi; U=(an-C).T@np.sin(t)/36; V=(an-C).T@np.cos(t)/36
err=np.abs(C+np.outer(np.sin(t),U)+np.outer(np.cos(t),V)-an).max()
print('const SKIP_ANNEAU = { x: %.1f, y: %.1f, ux: %.2f, uy: %.2f, vx: %.2f, vy: %.2f };'%(*C,*U,*V),'ecart max px',round(float(err),2))
