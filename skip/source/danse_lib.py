"""Skip essaie de danser : son corps entier, pose par pose (jambes et bras par cinematique inverse, longueurs fixes).
Choix de Hedi (17 decembre) : pile en rythme, la tete qui hoche a chaque temps, mais il ne sait pas quoi faire de son corps.
Une boucle de 64 images sur 8 temps, et 6 images pour y entrer depuis sa pose de repos (a l envers pour en sortir).
Genoux et tete : sur chaque temps. Les bras : un geste par temps (BRAS), commence puis abandonne ; il regarde celui qui vient de bouger."""
from piece_lib import *
NB,NE=64,6
PM=D/U                                                                                   # pixels d image par metre
def zone_px(x,y,l,h): return dict(x0=-.90+x/PM,x1=-.90+(x+l)/PM,z1=2.56-y/PM,z0=2.56-(y+h)/PM,w=l,h=h)   # dans l image du corps
DANSE=zone_px(-48,-164,520,779)                                                          # SKD dans ui/chambre/skip_danse.js
B=pose_piece(0); TB=B['T'].copy()
def ik2(a,w,l1,l2,pole):
    v=w-a; d=min(v.length,(l1+l2)*.9985); u=v.normalized(); w=a+u*d; q=(l1*l1-l2*l2+d*d)/(2*d); h=math.sqrt(max(l1*l1-q*q,0)); p=V(pole); p=(p-u*p.dot(u)).normalized(); return a+u*q+p*h,w
EP=[TB@V((s*.305,.006,2.196)) for s in(-1,1)]; LB=[((V(B['coude'][k])-EP[k]).length,(V(B['poignet'][k])-V(B['coude'][k])).length) for k in(0,1)]
LJ=[((V(B['genou'][k])-V(B['hanche'][k])).length,(V(B['cheville'][k])-V(B['genou'][k])).length) for k in(0,1)]
def doux(x): x=min(1,max(0,x)); return x*x*(3-2*x)
# Les gestes d un bras, pour le cote s (-1 : gauche de l ecran) : poignet, coude vers, doigts vers, paume vers, doigts plies, pouce
GESTES=dict(
    pend=lambda s:((s*.52,-.10,1.44),(s,.5,-.1),(s*.05,-.12,-1),(-s*.7,-.6,0),(.10,.14,.12),(.25,.2,.15)),          # raide, un peu ecarte
    coude=lambda s:((s*.36,-.40,1.86),(s*.5,.6,-1),(0,-1,.05),(-s,0,0),(.06,.08,.08),(.2,.2,.15)),                   # l avant-bras a l equerre
    bof=lambda s:((s*(.64 if s<0 else .565),-.30,1.86),(s*.4,.5,-1),(s*(.75 if s<0 else .60),-.55 if s<0 else -.75,.12),(0,-.25,1),(.12,.16,.14),(.2,.2,.15)),             # les paumes vers le haut : et maintenant ?
    hanche=lambda s:((s*.275,-.115,1.635),(s,.35,.1),(-s*.55,-.35,-.60),(-s*.2,1,-.2),(.22,.30,.25),(.25,.2,.15)),    # la main sur la hanche
    doigt=lambda s:((s*.56,-.28,2.30),(s*.8,.25,-1),(s*.02,-.10,1),(-s*.1,-1,0),[(.03,.04,.04),(1.3,1.5,.9),(1.4,1.5,.9),(1.4,1.5,.9)],(.7,.6,.4)),   # un doigt leve, comme s il avait une idee
    pingouin=lambda s:((s*.60,-.06,1.52),(s,.6,-.2),(s*.95,-.22,.10),(0,-.1,-1),(.04,.05,.05),(.1,.1,.1)))           # les mains a plat, dehors
# Temps par temps : bras de gauche, bras de droite (a l ecran), ou il regarde (degres, - : a gauche), tete penchee, pied leve (-1 gauche, 1 droite)
PAS=[('pend','pend',-12,0,0),('coude','pend',-46,0,0),('coude','coude',18,0,0),('bof','bof',-10,.14,0),
     ('hanche','bof',-44,0,0),('hanche','doigt',22,-.05,0),('pingouin','doigt',-40,.05,-1),('pingouin','pingouin',-10,-.13,0)]
def _vec(q):
    w,po,d,p,c,t=q; c=c if isinstance(c,list) else [c]*4; return [V(w),V(po).normalized(),V(d).normalized(),V(p).normalized(),c,t]
def _mel(a,b,f):
    r=[a[0].lerp(b[0],f)+V((0,-.06*math.sin(math.pi*f),0))]+[a[i].lerp(b[i],f).normalized() for i in(1,2,3)]
    return r+[[tuple(x+(y-x)*f for x,y in zip(u,v)) for u,v in zip(a[4],b[4])],tuple(x+(y-x)*f for x,y in zip(a[5],b[5]))]
def danse(f,k=1.):
    """f : ou on en est dans la boucle (0 a 1, huit temps). k : 0 au repos, 1 en pleine danse"""
    t=(f%1)*8; i=int(t)%8; u=t-int(t); g=doux((u-.50)/.50); A,Z=PAS[i],PAS[(i+1)%8]           # chaque geste arrive pile sur le temps
    coup=max(0,1-u/.42)**1.6+max(0,(u-.72)/.28)**2; coup=min(1,coup)                            # genoux et tete : en bas sur le temps, d un coup sec
    poids=math.sin(2*math.pi*f*2+.3); dx=k*.026*poids; roul=k*.026*poids; pen=k*.035*coup; bas=k*(.012+.050*coup)
    pivot=Matrix.Translation((0,0,1.50)); T=Matrix.Translation((dx,0,-bas))@pivot@Matrix.Rotation(roul,4,'Y')@Matrix.Rotation(pen,4,'X')@pivot.inverted()@TB
    P=dict(B); P['T']=T; bassin=Matrix.Translation((dx,0,-bas)); P['hanche']=[bassin@V(h) for h in B['hanche']]; P['cheville']=[]; P['genou']=[]; P['leve']=[]; P['tape']=[]
    leve=lambda q,s:1. if q[4]==s else 0.
    for j,s in enumerate((-1,1)):
        l=k*(leve(A,s)+(leve(Z,s)-leve(A,s))*g); a=V(B['cheville'][j]); yaw=B['yaw'][j]; tp=0
        if s>0 and not l: tp=k*(0 if u<.45 else doux((u-.45)/.22) if u<.88 else max(0,1-(u-.88)/.11))*.24*(i%2==0)   # la pointe du pied droit tape un temps sur deux
        h=Matrix.Rotation(yaw,3,'Z')@V((0,.085,-.125)); r=Matrix.Rotation(yaw,3,'Z')@Matrix.Rotation(-tp,3,'X')@Matrix.Rotation(-yaw,3,'Z'); a=a+h-r@h+V((0,-.10*l,.20*l))
        pole=V((s*.22+(-.10*l if s<0 else 0),-1,.1+.5*l)); g_,a=ik2(P['hanche'][j],a,*LJ[j],pole); P['genou'].append(g_); P['cheville'].append(a); P['leve'].append(l*1.1); P['tape'].append(tp)
    P['coude']=[];P['poignet']=[];P['av_bras']=[];P['main']=[]
    for j,s in enumerate((-1,1)):
        q=_mel(_vec(GESTES[A[j]](s)),_vec(GESTES[Z[j]](s)),g); r=B['main'][j]; p0=V(B['coude'][j])-(EP[j]+V(B['poignet'][j]))/2
        repos=[V(B['poignet'][j]),p0.normalized(),V(r['d']).normalized(),V(r['p']).normalized(),[r['c']]*4,r.get('po',(.30,.22,.18))]
        w,po,d,p,c,tc=_mel(repos,q,k) if k<1 else q; w=w+V((dx,0,-bas*.7)); cc=T@V((s*.305,.006,2.196)); e,w=ik2(cc,w,*LB[j],po)
        P['coude'].append(e); P['poignet'].append(w); P['av_bras'].append(V(B['av_bras'][j]).lerp(V((s*.7,-.7,.1)),k)); P['main'].append(dict(d=d,p=p,c=c,po=tc,s=-s))
    vue=doux((u-.12)/.34); Y=PAS[(i-1)%8]                                                       # la tete se tourne juste apres le temps, vers le bras qui vient de bouger
    ty=math.radians(-15+((Y[2]+(A[2]-Y[2])*vue)+15)*k); pc=k*(Y[3]+(A[3]-Y[3])*vue); tp=.15+k*(-.05+.27*coup)
    P['tete']=T@TB.inverted()@Matrix.Translation((0,-.052-.03*tp,2.690-.02*tp))@Matrix.Rotation(ty-FACE,4,'Z')@Matrix.Rotation(pc,4,'Y')@Matrix.Rotation(tp-pen,4,'X')@Matrix.Scale(1.27,4)
    def manteau(s,ff,p0):                                                                        # la cape ne bouge presque pas : un petit coup a chaque temps
        p3=V((s*(.085+.590*ff)-dx*.8,.47-.20*ff+.02*k*coup,.050+.10*ff*ff+.012*k*coup)); return p0,p0+V((s*(.015+.05*ff),.130,-.42)),p3+V((-s*(.020+.11*ff)+dx,-.02,.72)),p3
    P['manteau']=manteau; P['aureole']=False; return P
POSES=[danse(i/NB) for i in range(NB)]+[danse(0,doux((i+1)/(NE+1))) for i in range(NE)]
POSES_I=[danse((i+.5)/NB) for i in range(NB)]                                              # les images d entre-deux : deux fois plus fluide (pas_0i, pas_1i...)
NOMS=[chr(97+i//26)+chr(97+i%26) for i in range(NB+NE)]
# ---- Moins de travail pour le processeur : une piece deja faite est reprise telle quelle, seule sa place change
_constr=corps.construire; _faites={}
def construire_vite(fn,lo,hi,res,m,nom,M,cle='',**k):
    """les longueurs sont arrondies au millimetre : sinon un bras change d un milliardieme a chaque pose et tout est recalcule"""
    r=lambda q:tuple(round(float(x),3) for x in q); c=round(float(cle),3) if isinstance(cle,(int,float)) else cle; q=(r(lo),r(hi),res,nom,c)
    if q not in _faites:
        av=set(bpy.data.objects); _constr(fn,r(lo),r(hi),res,m,nom,M,c,**k); _faites[q]=[(o.name,o.data,[s.material for s in o.material_slots]) for o in bpy.data.objects if o not in av]
        for _,d,_m in _faites[q]: d.use_fake_user=True
        return
    for n,d,_m in _faites[q]:
        o=bpy.data.objects.new(n,d); bpy.context.scene.collection.objects.link(o); o.matrix_world=M
corps.construire=construire_vite
def modele(f):
    """une partie rigide (tete, torse) : construite une fois, puis copiee a sa place"""
    g=[]
    def h(m,H,*a,**k):
        if not g:
            av=set(bpy.data.objects); f(m,H,*a,**k); bpy.context.view_layer.update(); I=H.inverted(); ob=[o for o in bpy.data.objects if o not in av]
            for o in ob: o.data.use_fake_user=True
            g.extend((o.name,o.data,I@o.matrix_world,[(d.type,{p.identifier:getattr(d,p.identifier) for p in d.bl_rna.properties if not p.is_readonly and p.type in('FLOAT','INT','BOOLEAN','ENUM') and not getattr(p,'is_array',False)}) for d in o.modifiers]) for o in ob); return
        for n,d,X,mods in g:
            o=bpy.data.objects.new(n,d); bpy.context.scene.collection.objects.link(o); o.matrix_world=H@X
            for t,v in mods:
                q=o.modifiers.new('b',t)
                for a_,b_ in v.items():
                    try: setattr(q,a_,b_)
                    except Exception: pass
    return h
corps.torse=modele(corps.torse)
_pied=corps.pied; _cou=corps.cou; _tete=modele(corps.tete)
def monter_pose(m,P,tete_vue=True):
    """tout son corps dans cette pose. P['leve'] : le pied bascule sur la pointe ; P['tape'] : la pointe se leve, le talon reste au sol"""
    av=set(bpy.data.objects); caches=[]
    def pied(an,s,mm,yaw):
        j=(s+1)//2; q=set(bpy.data.objects); _pied(an,s,mm,yaw); Z=lambda r:Matrix.Rotation(r,4,'Z'); X=lambda r:Matrix.Rotation(r,4,'X'); M=Matrix.Translation
        R=M(an)@Z(yaw)@X(P.get('leve',(0,0))[j]*.30-P.get('tape',(0,0))[j])@Z(-yaw)@M((0,0,-.125))@M((-an.x,-an.y,0)); bpy.context.view_layer.update()
        for o in [o for o in bpy.data.objects if o not in q]: o.matrix_world=R@o.matrix_world
    def tete_(*a,**k):
        q=set(bpy.data.objects); _tete(*a,**k); caches.extend(o for o in bpy.data.objects if o not in q)
    def cou_(*a,**k):
        q=set(bpy.data.objects); _cou(*a,**k); caches.extend(o for o in bpy.data.objects if o not in q)          # sans la tete, pas de cou : il vient avec elle
    corps.pied=pied; corps.tete=tete_; corps.cou=cou_
    try: ajoute(lambda:corps.skip(m,P,.0013,.0034,.0028))
    finally: corps.pied=_pied; corps.tete=_tete; corps.cou=_cou
    if not tete_vue: camvis(caches,False)
    return [o for o in bpy.data.objects if o not in av]
def enlever(ob):
    """retire les objets d une pose, et leurs maillages (sinon la memoire se remplit)"""
    for o in ob: bpy.data.objects.remove(o)
    for t in (bpy.data.meshes,bpy.data.curves):
        for d in [d for d in t if d.users==0]: t.remove(d)
