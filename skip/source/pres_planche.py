"""Les images de pres_rendu.py -> skip/pres.webp (le visage : 6 couches l une sous l autre), skip/presa.webp (l aureole : 5 couches)
et skip/presm.webp (les pieces qui bougent : un bloc par piece, ses images cote a cote, 6 couches : metal, reflets, cote, yeux, masque, forme).
Verifie aussi que ui/skip_pres/skip_pres.js a les bonnes mesures (SKP), et les y ecrit sinon. « brouillon » : prend o/pres_brouillon."""
import numpy as np,cv2,json,os,sys,re,OpenEXR
BR='brouillon' in sys.argv; O='o/pres_brouillon/' if BR else 'o/pres/'; D='../'; MAX=3
geo=json.load(open(O+'geo.json')); L,H=geo['l'],geo['h']; e=L/2560; B=geo['boites']
def lire(n):
    f=O+n+'.exr'
    if not os.path.exists(f): return None
    c=OpenEXR.File(f).channels(); k=list(c)[0]; a=c[k].pixels if len(c)==1 else np.stack([c[q].pixels for q in 'RGBA'],-1); return np.ascontiguousarray(a).astype(np.float32)
def Y(a): return a[:,:,0]*.30+a[:,:,1]*.45+a[:,:,2]*.25
def enc(x): return (np.clip(x/MAX,0,1)**(1/2.2)*255+.5).astype(np.uint8)
def plein(x,a):   # sous les bords transparents : la couleur du bord, pas du noir
    k=np.clip(a,0,1); v=x/np.maximum(k,.04); f=(k>.5).astype(np.float32); s=max(1.,3*e); b=cv2.GaussianBlur(v*f,(0,0),s)/np.maximum(cv2.GaussianBlur(f,(0,0),s),1e-3); return np.where(k>.12,v,np.where(k>0,b,0))
def halo(x,s,g):  # un peu de lumiere autour de ce qui brille
    h=np.clip(x-.5,0,4); return x+sum(cv2.GaussianBlur(h,(0,0),max(.6,q*e))*g/(i+1) for i,q in enumerate(s))
lumi=lambda a:np.max(a[:,:,:3],2)
# ---------- les mesures pour la page (SKP dans ui/skip_pres/skip_pres.js)
ORDRE=('turbine','bagueg','bagued','irisg','irisd','cling','clind'); N=lambda p:geo['images'][re.sub(r'\d|[gd]$','',p)]
def ellipse(pts):
    an=np.array(pts); C=an.mean(0); n=len(an); t=np.arange(n)/n*2*np.pi; U=(an-C).T@np.sin(t)/(n/2); W=(an-C).T@np.cos(t)/(n/2)
    return dict(x=round(float(C[0]),1),y=round(float(C[1]),1),ux=round(float(U[0]),2),uy=round(float(U[1]),2),vx=round(float(W[0]),2),vy=round(float(W[1]),2))
skp=dict(l=L,h=H,aur=B['aureole'],anneau=ellipse(geo['anneau']),heure=ellipse(geo['heure']),yeux={k:[round(v[0],1),round(v[1],1)] for k,v in geo['yeux'].items()},
    pieces=[dict(nom=p,b=B[p],n=N(p)) for p in ORDRE])
ligne=json.dumps(skp,separators=(',',':'))
def mesures():
    js='../../ui/skip_pres/skip_pres.js'
    if BR or not os.path.exists(js): print('mesures :\n'+ligne); return
    s=open(js,encoding='utf-8',newline='').read(); m_=re.search(r'/\*GEO\*/(.*?)/\*FIN\*/',s,re.S)
    if m_ and m_.group(1).strip()==ligne: print('mesures : les memes que dans skip_pres.js')
    elif m_: open(js,'w',encoding='utf-8',newline='').write(s[:m_.start(1)]+ligne+s[m_.end(1):]); print('mesures : elles avaient change, je les ai ecrites dans ui/skip_pres/skip_pres.js')
    else: print('mesures : reperes /*GEO*/ introuvables dans skip_pres.js. A coller a la main :\n'+ligne)
if 'mesures' in sys.argv: mesures(); sys.exit()
manque=[n for n in ['f_'+k for k in('metal','piece','cote','lum','yeux')]+['a_'+k for k in('metal','piece','cote','lum')] if not os.path.exists(O+n+'.exr')]
if manque: sys.exit('il manque des images ('+', '.join(manque)+') : relance pres_rendu.py')
# ---------- le visage
f=lire('f_metal'); al=np.clip(f[:,:,3],0,1); Fp=lire('f_piece'); Fc=lire('f_cote'); HY=halo(lumi(lire('f_yeux')),(4,12,30),.9)
V=[enc(plein(Y(f),al)),enc(plein(Y(Fp),al)),enc(plein(Y(Fc),al)),enc(halo(lumi(lire('f_lum')),(5,16,44),.55)),enc(HY),(al*255+.5).astype(np.uint8)]
nom=D+('presb' if BR else 'pres')+'.webp'; cv2.imwrite(nom,np.vstack(V),[cv2.IMWRITE_WEBP_QUALITY,92]); print('visage',np.vstack(V).shape,os.path.getsize(nom)//1024,'Ko')
# ---------- l aureole
a=lire('a_metal'); aa=a[:,:,3]
A=[enc(plein(Y(a),aa)),enc(plein(Y(lire('a_piece')),aa)),enc(plein(Y(lire('a_cote')),aa)),enc(halo(lumi(lire('a_lum')),(4,12),.5)),(np.clip(aa,0,1)*255+.5).astype(np.uint8)]
x0,y0,x1,y1=B['aureole']; assert A[0].shape==(y1-y0,x1-x0),('aureole',A[0].shape,B['aureole'])
nom=D+('presba' if BR else 'presa')+'.webp'; cv2.imwrite(nom,np.vstack(A),[cv2.IMWRITE_WEBP_QUALITY,92]); print('aureole',np.vstack(A).shape,os.path.getsize(nom)//1024,'Ko')
# ---------- les pieces qui bougent
blocs=[]; larg=max(N(p)*(B[p][2]-B[p][0]) for p in ORDRE); ok=True
for p in ORDRE:
    x0,y0,x1,y1=B[p]; w,h=x1-x0,y1-y0; n=N(p); bloc=np.zeros((6*h,larg),np.uint8)
    M=geo['masques'][p]; poly=lambda q:[np.round(cv2.convexHull((np.array(q,np.float64)-(x0,y0)).astype(np.float32)).reshape(-1,2)*4).astype(np.int32)]
    m=np.zeros((h*4,w*4),np.uint8); cv2.fillPoly(m,poly(M['dehors']),255)
    if M['dedans']: cv2.fillPoly(m,poly(M['dedans']),0)
    m=cv2.resize(m,(w,h),interpolation=cv2.INTER_AREA).astype(np.float32)
    m=cv2.GaussianBlur(m,(0,0),max(.8,2.2*e)); m=np.clip((m-40)/150,0,1); masque=(m*255+.5).astype(np.uint8)
    # chaque image : la grande image, plus ce qui a change depuis le repos de ce coin (ref). Le bord du rond ne se voit plus.
    co=lambda a_:a_[y0:y1,x0:x1]; ref={k:lire(f'{p}_ref_{k}') for k in('metal','piece','cote','yeux')}
    if ref['metal'] is None: ok=False; print(p,': il manque son image au repos (ref)'); blocs.append(bloc); continue
    fond=dict(metal=co(Y(f)),piece=co(Y(Fp)),cote=co(Y(Fc)),yeux=co(HY),forme=co(al))
    for i in range(n):
        if not all(os.path.exists(f'{O}{p}_{i}_{k}.exr') for k in('metal','piece','cote')): ok=False; print(p,i,': il manque des images'); continue
        b=lire(f'{p}_{i}_metal'); assert b.shape[:2]==(h,w),(p,b.shape,(h,w)); ba=np.clip(fond['forme']+b[:,:,3]-ref['metal'][:,:,3],0,1)
        c=[enc(plein(np.maximum(fond[k]+Y(lire(f'{p}_{i}_{k}') if k!='metal' else b)-Y(ref[k]),0),ba)) for k in('metal','piece','cote')]
        y=lire(f'{p}_{i}_yeux'); c.append(enc(np.maximum(fond['yeux']+halo(lumi(y),(4,12,30),.9)-halo(lumi(ref['yeux']),(4,12,30),.9),0)) if y is not None else np.zeros((h,w),np.uint8))
        c.append(masque); c.append((ba*255+.5).astype(np.uint8))       # forme : une piece au bord de sa tete depasse dans le vide
        for q,v in enumerate(c): bloc[q*h:(q+1)*h,i*w:(i+1)*w]=v
    blocs.append(bloc)
nom=D+('presbm' if BR else 'presm')+'.webp'; P=np.vstack(blocs); cv2.imwrite(nom,P,[cv2.IMWRITE_WEBP_QUALITY,92]); print('pieces',P.shape,os.path.getsize(nom)//1024,'Ko','' if ok else '(incomplet)')
mesures()
print('FINI. Recharge le dashboard (Ctrl+R), puis garde le clic appuye sur Skip.')
