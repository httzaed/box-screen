"""Rend Skip de pres (o/pres/<nom>_<couche>.exr). Se reprend ou il s est arrete.
python pres_rendu.py             tout, en qualite finale (2560 x 1440)
python pres_rendu.py brouillon   vite fait, petit (dans o/pres_brouillon)
python pres_rendu.py mesures     ne rend rien : ecrit seulement o/pres/geo.json (ou est chaque piece dans l image)
Ensuite : python pres_planche.py"""
from pres_lib import *
MESURES='mesures' in sys.argv
t0=time.time(); reset(); m=tout(); world(top=(.36,.385,.43),bot=(.05,.053,.060)); P,cp,tt,base,cou_=monter_pres(m); oeil_pres(); print('tot monte en',round(time.time()-t0),'s',flush=True)
fait=lambda n:os.path.exists(f'{OUT}/{n}.exr')
SPP=dict(metal=192,piece=192,cote=192,lum=128,yeux=96)
ech=LARGEUR/2560

# ---------- ou sont les pieces
E_M=axe_moyeu(COTE); E_O={s:axe_oeil(s) for s in(-1,1)}; GD={-1:'g',1:'d'}
B=dict(turbine=boite(cercle(P,E_M,.0335,.012),6*ech))
MASQUES=dict(turbine=(cercle(P,E_M,.0262,.0105,40),None))   # le rond dans lequel chaque piece bouge (pres_planche.py : hors de lui, la grande image)
for s in(-1,1):
    q=GD[s]; B['bague'+q]=boite(cercle(P,E_O[s],.0312,.0124),5*ech); B['iris'+q]=boite(cercle(P,E_O[s],.0170,.004),4*ech); B['clin'+q]=boite(cercle(P,E_O[s],.0275,.010)+cercle(P,E_O[s],.0275,.0),5*ech)
    MASQUES['bague'+q]=(cercle(P,E_O[s],.0309,.0124,48),cercle(P,E_O[s],.0274,.0124,48)); MASQUES['iris'+q]=(cercle(P,E_O[s],.0160,.004,40),None); MASQUES['clin'+q]=(cercle(P,E_O[s],.0262,.006,40),None)
Ha=Matrix.Translation((0,-.052,2.690))@Matrix.Scale(1.27,4)@Matrix.Translation((0,.155,.030)); R=.315-.0482
anneau=[px(G@Ha@V((R*math.sin(i/72*2*math.pi),-.0062,R*math.cos(i/72*2*math.pi)))) for i in range(72)]
B['aureole']=boite([G@Ha@V(((.315+.040)*math.sin(i/48*2*math.pi),0,(.315+.040)*math.cos(i/48*2*math.pi))) for i in range(48)],26*ech)
heure=[px(p) for p in cercle(P,E_M,.0247,.0150,48)]                    # le petit anneau de lumiere de l oreille, au-dessus des 48 graduations
yeux={GD[s]:px(elargi(P)@HW(P)@E_O[s]@V((0,0,.0046))) for s in(-1,1)}
pts=lambda c:[px(p) for p in c] if c else None
geo=dict(l=LARGEUR,h=HAUTEUR,boites=B,masques={k:dict(dehors=pts(v[0]),dedans=pts(v[1])) for k,v in MASQUES.items()},anneau=anneau,heure=heure,yeux=yeux,images=IMAGES)
json.dump(geo,open(OUT+'/geo.json','w')); print('tot mesures',{k:v for k,v in B.items()},flush=True)
if MESURES: sys.exit()

# ---------- l aureole, seule (le point blanc au bout est dessine par la page)
tous=cp+tt+cou_
if not all(fait('a_'+k) for k in COUCHES[:4]):
    for o in tous: o.hide_render=True
    au=ajoute(lambda:aureole(m,Ha,tour=.9995))
    for o in au:
        if any(sl.material and sl.material.name.startswith('blanc') for sl in o.material_slots): o.hide_render=True
    for k in COUCHES[:4]:
        if fait('a_'+k): continue
        allume(k); tire_pres('a_'+k,SPP[k]*3//4,B['aureole']); print('tot aureole',k,round(time.time()-t0),'s',flush=True)
    for o in au: bpy.data.objects.remove(o)
    for o in tous: o.hide_render=False
# ---------- le visage en grand
for k in COUCHES:
    if fait('f_'+k): continue
    allume(k); tire_pres('f_'+k,SPP[k]); print('tot visage',k,round(time.time()-t0),'s',flush=True)
# ---------- les pieces qui bougent : une suite d images de leur coin
def suite(nom,n,pose,couches):
    """pose(i) met la piece a l image i ; rend chaque image qui manque. D abord son coin au repos (ref) : pres_planche.py ne garde
    de chaque image que ce qui a change depuis, pose sur la grande image. Sans ca, le bord du rond se verrait (le grain n est jamais le meme)."""
    for k in couches:
        if not fait(f'{nom}_ref_{k}'): allume(k); tire_pres(f'{nom}_ref_{k}',SPP[k],B[nom])
    for i in range(n):
        if all(fait(f'{nom}_{i}_{k}') for k in couches): continue
        pose(i)
        for k in couches:
            if not fait(f'{nom}_{i}_{k}'): allume(k); tire_pres(f'{nom}_{i}_{k}',SPP[k],B[nom])
    print('tot',nom,round(time.time()-t0),'s',flush=True)
T=Tourne(pres_de(tt,P,E_M@Matrix.Translation((0,0,.0105)),'turbine'),P,E_M); suite('turbine',IMAGES['turbine'],lambda i:T.a_(i/IMAGES['turbine']*2*math.pi/26),COUCHES[:3]); T.remet()
QUATRE=('metal','piece','cote','yeux')
for s in(-1,1):       # la bague graduee autour de l oeil (32 traits), puis les lames du diaphragme
    T=Tourne(pres_de(tt,P,E_O[s]@Matrix.Translation((0,0,.0124)),'petits'),P,E_O[s]); suite('bague'+GD[s],IMAGES['bague'],lambda i:T.a_(i/IMAGES['bague']*2*math.pi/32),COUCHES[:3]); T.remet()
    I=Iris(pres_de(tt,P,E_O[s]@Matrix.Translation((0,0,.003)),'iris'),P,base); suite('iris'+GD[s],IMAGES['iris'],lambda i:I.a_(OUVERTURES[i]),QUATRE); I.remet()
for s in(-1,1):
    q=GD[s]; c0=elargi(P)@HW(P)@E_O[s]@V((0,0,0)); hauts=[o for o in tt if o.name.startswith('paupiere') and o.material_slots[0].material.name.startswith('titane')]
    vraie=min(hauts,key=lambda o:(sum((o.matrix_world@V(c) for c in o.bound_box),V())/8-c0).length); neuve=[None]
    def pose(i,s=s,vraie=vraie,neuve=neuve):
        if neuve[0]: bpy.data.objects.remove(neuve[0])
        vraie.hide_render=True; neuve[0]=paupiere(m,P,base,vraie,s,CLINS[i])
    suite('clin'+q,IMAGES['clin'],pose,QUATRE)
    if neuve[0]: bpy.data.objects.remove(neuve[0])
    vraie.hide_render=False
print('tot FINI en',round((time.time()-t0)/60),'min. Ensuite : pres_planche.py',flush=True)
