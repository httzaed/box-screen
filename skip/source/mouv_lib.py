"""Les petits mouvements de Skip dans la chambre : taper du pied gauche, pianoter, la main sur le coeur, faire coucou.
Chaque mouvement est une zone de l image du corps et une suite de poses ; l image 0 est sa pose de repos.
Les memes zones sont dans SKM (ui/chambre/skip_mouv.js)."""
from danse_lib import *
def base():
    P=dict(B); P['tete']=Matrix.Translation((0,-.0565,2.687))@Matrix.Rotation(math.radians(-15)-FACE,4,'Z')@Matrix.Rotation(.15,4,'X')@Matrix.Scale(1.27,4); return P
def pied_tape(k):
    """la pointe du pied gauche se leve, le talon reste au sol : la cheville recule un peu et le genou suit"""
    P=base(); an=k*.30; a=V(B['cheville'][1]); yaw=B['yaw'][1]; h=Matrix.Rotation(yaw,3,'Z')@V((0,.085,-.125)); r=Matrix.Rotation(yaw,3,'Z')@Matrix.Rotation(-an,3,'X')@Matrix.Rotation(-yaw,3,'Z'); a2=a+h-r@h
    g0=V(B['genou'][1]); H=V(B['hanche'][1]); g,a2=ik2(H,a2,*LJ[1],g0-(H+a)/2+V((0,-.06*k,0))); P['genou']=[B['genou'][0],g]; P['cheville']=[B['cheville'][0],a2]; P['tape']=(0,an); return P
def doigts(f):
    """une vague sur les quatre doigts de la main gauche, de l index au petit doigt ou l inverse"""
    P=base(); r=dict(B['main'][1]); c=[]
    for i in range(4):
        q=f*1.9-i*.28; k=math.sin(math.pi*q)**2 if 0<q<1 else 0; c.append(tuple(x+y*k for x,y in zip(r['c'],(.62,.75,.50))))
    r['c']=c; P['main']=[B['main'][0],r]; return P
def bras_vers(j,k,w,pole,d,p,c,po,av,arc=0):
    """le bras j (0 a gauche de l ecran, 1 a droite) va de son repos (k 0) vers la pose (k 1)"""
    P=base(); w0=V(B['poignet'][j]); p0=V(B['coude'][j])-(EP[j]+w0)/2; W=w0.lerp(V(w),k)+V((0,-arc*math.sin(math.pi*k),0)); e,W=ik2(EP[j],W,*LB[j],p0.normalized().lerp(V(pole).normalized(),k)); r=dict(B['main'][j]); n=lambda a,b:V(a).normalized().lerp(V(b).normalized(),k)
    mx=lambda u,v:tuple(x+(y-x)*k for x,y in zip(u,v)); r.update(d=n(r['d'],d),p=n(r['p'],p),c=mx(r['c'],c),po=mx(r.get('po',(.30,.22,.18)),po))
    for q,v in (('coude',e),('poignet',W),('av_bras',V(B['av_bras'][j]).lerp(V(av),k)),('main',r)): l=list(B[q]); l[j]=v; P[q]=l
    return P
def sur_coeur(k): return bras_vers(1,k,(.235,-.345,1.965),(1,.15,-.75),(-1,-.02,.22),(-.10,1,.05),(.10,.14,.12),(.12,.12,.10),(.5,-.8,.2),.07)
def coucou(k,pen=0): return bras_vers(0,k,(-.63+.05*pen,-.34,2.10),(-.7,.35,-1),(.42*pen-.02,-.06,1),(0,-1,0),(.04,.06,.06),(.16,.14,.12),(-.5,-.8,.2),.10)
MOUV=dict(
    pied=((195,215,125,400),[pied_tape(doux(i/6)) for i in range(7)]),
    main=((330,245,85,115),[doigts(i/8) for i in range(8)]),
    coeur=((140,50,262,320),[sur_coeur(doux(i/9)) for i in range(10)]),
    salut=((0,-30,180,400),[coucou(doux(i/7),-doux(i/7)) for i in range(8)]+[coucou(1,-math.cos(math.pi*i/5)) for i in range(1,6)]))
PIED_I=[pied_tape(doux((i+.5)/6)) for i in range(6)]      # entre deux images du pied : pied_0i, pied_1i...
