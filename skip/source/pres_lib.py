"""Skip de pres (17 decembre, idee choisie par Hedi) : son visage en grand, plein ecran, et les pieces de sa tete qui bougent.
Une grande image fixe en couches (comme le corps : metal, reflets, lumiere de cote, lumieres, yeux, forme), l aureole a part,
et pour chaque piece qui bouge une petite suite d images de son coin (PIECES). Une piece qui tourne et qui se repete
(26 ailettes, 14 dents) n a besoin que des images d un seul pas : la suite boucle.
La page : ui/skip_pres/skip_pres.js (SKP a les memes mesures : pres_planche.py les verifie)."""
import sys; sys.path.insert(0,'.')
from piece_lib import *
from bpy_extras.object_utils import world_to_camera_view as w2c
BR='brouillon' in sys.argv
LARGEUR,HAUTEUR=(int(os.environ.get("PRES_L",640)),int(os.environ.get("PRES_L",640))*9//16) if BR else (2560,1440)
SANS_CORPS='sanscorps' in sys.argv                        # la tete et le cou seulement (essais)
OUT=os.path.join(os.getcwd(),'o','pres_brouillon' if BR else 'pres'); os.makedirs(OUT,exist_ok=True)
TOUR,BAISSE=math.radians(0),.07                           # sa tete, de face
REGARD=(.30,.035)                                         # ses yeux vers nous
OUVERT=.85                                                # ses paupieres, plus ouvertes que dans la chambre (.66) : on voit ses lames
FIN=float(os.environ.get("PRES_FIN",.0009))             # la finesse de la tete (la chambre : .0013) ; de pres il en faut plus
AZ,HAUT,LOIN,FOCALE=math.radians(44),-.10,2.05,85                   # l oeil : de trois quarts, un peu d en bas
VISE=V((.085,-.02,2.700))
COUCHES=('metal','piece','cote','lum','yeux')
HW=lambda P:G@P['tete']                                   # la tete dans la scene (avec sa taille)
M0=Matrix.Scale(1.27,4)

def monter_pres(m):
    """le corps (sans tete), la tete posee une fois, le cou. Rend P, corps, tete, base, cou"""
    P=pose_piece(0); cp=[]
    if not SANS_CORPS:
        vraie=corps.tete; corps.tete=lambda *a,**k:None; vcou=corps.cou; corps.cou=lambda *a,**k:None
        cp=ajoute(lambda:skip(m,P,.0013,.0034,.0028)); corps.tete=vraie; corps.cou=vcou
    av=set(bpy.data.objects); tete(m,M0,FIN,eye_open=OUVERT,regard=REGARD); tt=[o for o in bpy.data.objects if o not in av]; bpy.context.view_layer.update()
    base={o.name:(M0.inverted()@o.matrix_world) for o in tt}
    c=poser_tete(m,P,tt,base,TOUR,BAISSE); bpy.context.view_layer.update(); return P,cp,tt,base,c
def oeil_pres():
    for o in list(bpy.data.objects):
        if o.type=='CAMERA': bpy.data.objects.remove(o)
    loc=VISE+V((math.sin(AZ)*LOIN,-math.cos(AZ)*LOIN,HAUT*LOIN)); o=camera(loc,VISE,FOCALE); c=o.data; c.sensor_width=36; c.sensor_fit='HORIZONTAL'
    c.dof.use_dof=True; c.dof.aperture_fstop=5.6; c.dof.focus_distance=(V((.07,-.20,2.72))-loc).length         # net sur l oeil, l aureole un peu floue
    s=bpy.context.scene; s.render.resolution_x=LARGEUR; s.render.resolution_y=HAUTEUR; s.render.resolution_percentage=100; bpy.context.view_layer.update(); return o
def lampes_pres(k):
    for o in list(bpy.data.objects):
        if o.type=='LIGHT': bpy.data.objects.remove(o)
    c=V((0,-.05,2.70)); w=bpy.context.scene.world.node_tree.nodes; bg=[n for n in w if n.type=='BACKGROUND'][0]; bg.inputs[1].default_value=0
    d=lambda az,h,r: c+V((math.sin(math.radians(az))*r,-math.cos(math.radians(az))*r,h))
    if k=='metal':   # une grande lumiere douce devant a gauche, haute ; presque rien de l autre cote
        bg.inputs[1].default_value=.22; softbox(d(-28,.95,2.6),c,(1.7,2.2),210,(.97,.98,1)); softbox(d(70,.10,2.8),c,(1.0,1.8),22,(.97,.98,1))
    if k=='piece':   # contre-jour : deux traits de lumiere derriere, et un ruban au-dessus
        softbox(d(152,.55,2.2),c,(.5,2.2),300); softbox(d(-128,.35,2.4),c,(.45,2.0),170); softbox(d(10,2.1,.8),c,(2.4,.30),90)
    if k=='cote':    # la couleur du dashboard, d en bas a droite
        softbox(d(86,-.75,1.9),c,(1.3,1.0),190); softbox(d(-70,-.9,2.0),c,(1.2,.5),28)
def allume(k):
    lampes_pres(k if k in('metal','piece','cote') else 'rien'); emission(1 if k=='lum' else 0,1 if k=='yeux' else 0)
def cadre_px(b=None):
    """b : (x0,y0,x1,y1) en pixels depuis le haut a gauche, ou rien pour l image entiere"""
    r=bpy.context.scene.render
    if b is None: r.use_border=False; r.use_crop_to_border=False; return
    r.use_border=True; r.use_crop_to_border=True; q=.25      # un quart de pixel de plus : Blender arrondit, et b[0]/LARGEUR*LARGEUR peut tomber juste en dessous
    r.border_min_x=(b[0]+q)/LARGEUR; r.border_max_x=(b[2]+q)/LARGEUR; r.border_min_y=(HAUTEUR-b[3]+q)/HAUTEUR; r.border_max_y=(HAUTEUR-b[1]+q)/HAUTEUR
def tire_pres(nom,spp,b=None):
    s=bpy.context.scene; s.render.film_transparent=True; s.render.image_settings.color_mode='RGBA'; cadre_px(b)
    render(f'{OUT}/{nom}.exr',LARGEUR,HAUTEUR,max(8,spp//6) if BR else spp)
def px(p):
    s=bpy.context.scene; v=w2c(s,s.camera,V(p)); return (v.x*LARGEUR,(1-v.y)*HAUTEUR)
def boite(pts,marge):
    q=[px(p) for p in pts]; x=[a for a,_ in q]; y=[b for _,b in q]
    return (max(0,int(min(x)-marge)),max(0,int(min(y)-marge)),min(LARGEUR,int(max(x)+marge)+1),min(HAUTEUR,int(max(y)+marge)+1))

# ---------- les pieces qui bougent
def elargi(P):
    H=HW(P); return H@ELARGIR@H.inverted()
def axe_moyeu(s):
    h=surf(HUB[0],HUB[1],-.010,s); fd=V((s,.03,0)).normalized(); return frame(h,h+fd)
def axe_oeil(s):
    e=surf(.0530,.0165,-.0190,s); fd=V((s*.25+REGARD[0],-1,-.02+REGARD[1])).normalized(); return frame(e,e+fd)@Matrix.Scale(1.02,4)
def cercle(P,E,r,z=0.,n=24):
    """des points du monde sur un cercle d une piece (pour savoir ou elle est dans l image)"""
    A=elargi(P); H=HW(P); return [A@H@E@V((r*math.cos(i/n*2*math.pi),r*math.sin(i/n*2*math.pi),z)) for i in range(n)]
def pres_de(tt,P,E,noms,r=.012):
    """l objet de la tete dont le milieu est au centre de cette piece"""
    c=elargi(P)@HW(P)@E@V((0,0,0)); bons=[]
    for o in tt:
        if not o.name.startswith(noms): continue
        bb=[o.matrix_world@V(q) for q in o.bound_box]; m_=sum(bb,V())/8
        if (m_-c).length<r*1.27*1.6: bons.append(((m_-c).length,o))
    assert bons,('piece introuvable',noms); return min(bons,key=lambda q:q[0])[1]
class Tourne:
    """fait tourner un objet autour de l axe d une piece, dans la tete d avant son elargissement, puis le remet"""
    def __init__(s,o,P,E): s.o=o; s.co=np.empty(len(o.data.vertices)*3,np.float32); o.data.vertices.foreach_get('co',s.co); A=elargi(P); X=HW(P)@E; W=o.matrix_world; s.a=W.inverted()@A@X; s.b=X.inverted()@A.inverted()@W
    def a_(s,angle):
        M=np.array(s.a@Matrix.Rotation(angle,4,'Z')@s.b,np.float32); v=s.co.reshape(-1,3); w=v@M[:3,:3].T+M[:3,3]; s.o.data.vertices.foreach_set('co',w.ravel()); s.o.data.update()
    def remet(s): s.o.data.vertices.foreach_set('co',s.co); s.o.data.update()
class Iris:
    """les 9 lames du diaphragme d un oeil : f plus grand, elles se retirent (ouvert) ; plus petit, elles se referment"""
    def __init__(s,o,P,base):
        s.o=o; s.co=np.empty(len(o.data.vertices)*3,np.float32); o.data.vertices.foreach_get('co',s.co)
        W0=M0@base[o.name]; A0=M0@ELARGIR@M0.inverted(); s.K=np.array(W0.inverted()@A0@W0,np.float64); s.Ki=np.linalg.inv(s.K)
    def a_(s,f):
        v=s.co.reshape(-1,3).astype(np.float64); u=v@s.Ki[:3,:3].T+s.Ki[:3,3]; r=np.hypot(u[:,0],u[:,1]); dedans=r<.0105; u[dedans,:2]*=f
        w=u@s.K[:3,:3].T+s.K[:3,3]; s.o.data.vertices.foreach_set('co',w.astype(np.float32).ravel()); s.o.data.update()
    def remet(s): s.o.data.vertices.foreach_set('co',s.co); s.o.data.update()
def paupiere(m,P,base,vraie,s,ouvert):
    """une paupiere du haut plus ou moins fermee, a la place de la vraie (meme forme que dans tete.py)"""
    def lid(a,b_,c2):
        r=np.sqrt(a*a+b_*b_+(c2+.004)**2); q=np.abs(r-.0222)-.0007
        return smax(np.maximum(q,-(c2-.002)),-(b_-(ouvert*.0185-.0085+.10*a*s)),.0008)
    W0=M0@base[vraie.name]; o=sdf_mesh(lid,(-.026,-.026,-.004),(.026,.026,.024),.0006,m['ti'],'clin',W0); A0=M0@ELARGIR@M0.inverted()
    o.data.transform(W0.inverted()@A0@W0); o.matrix_world=vraie.matrix_world.copy(); return o
# nom, cote (-1 : a gauche de sa tete vue par lui... ici le cote que l on voit est +1), sorte, nombre d images
COTE=1
IMAGES=dict(turbine=8,bague=4,iris=7,clin=5)
OUVERTURES=[.88+.12*i for i in range(IMAGES["iris"])]      # de ferme a ouvert ; la 2e est celle de la grande image
CLINS=[OUVERT-(OUVERT+.75)*((i+1)/IMAGES['clin'])**1.3 for i in range(IMAGES['clin'])]   # de presque ouvert a ferme
