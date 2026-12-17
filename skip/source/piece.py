"""Les images de Skip pour la chambre de Phospho : vues depuis le point de vue exact de la page (perspective 900 px),
en couches separees : base neutre, reflets de la piece, feu, lumieres (coeur), yeux, aureole, et la tete a chaque angle."""
import sys,time,json,os; sys.path.insert(0,'.')
import corps; from corps import *; from scene import *; import post,cv2
U=2.94/575                       # metres par pixel de la piece
PX,PZ=800,-470                   # ou il se tient dans la piece (X depuis le milieu, Z)
CAM=V((-PX*U,-(900-PZ)*U,540*U)) # l oeil de la page, depuis ses pieds
FACE=math.radians(-17)           # il est un peu tourne vers le milieu de la piece
D=1.4                            # pixels d image par pixel de piece
OUT='/home/claude/skip/o/piece'; os.makedirs(OUT,exist_ok=True)
G=Matrix.Rotation(FACE,4,'Z')
def zone(x0,x1,z0,z1): return dict(x0=x0,x1=x1,z0=z0,z1=z1,w=round((x1-x0)/U*D),h=round((z1-z0)/U*D))
CORPS=zone(-.90,.90,-.06,2.62); TETE=zone(-.42,.42,2.20,3.02); AUR=zone(-.58,.58,2.12,3.26)
def camera_zone(z):
    c=bpy.data.cameras.new('cam'); o=bpy.data.objects.new('cam',c); bpy.context.scene.collection.objects.link(o); d=-CAM.y
    o.matrix_world=Matrix.Translation(CAM)@Matrix.Rotation(math.pi/2,4,'X'); H=z['z1']-z['z0']; c.sensor_fit='VERTICAL'; c.sensor_height=24; c.sensor_width=24; c.lens=24*d/H
    c.shift_x=((z['x0']+z['x1'])/2-CAM.x)/H; c.shift_y=((z['z0']+z['z1'])/2-CAM.z)/H; bpy.context.scene.camera=o; return o
def pos(X,Y,Z): return V(((X-PX)*U,-(Z-PZ)*U,Y*U))    # un point de la piece (px) -> metres depuis ses pieds
def lampes(k):
    for o in list(bpy.data.objects):
        if o.type=='LIGHT': bpy.data.objects.remove(o)
    c=V((0,0,1.6)); w=bpy.context.scene.world.node_tree.nodes; bg=[n for n in w if n.type=='BACKGROUND'][0]; bg.inputs[1].default_value=0
    if k=='base':
        bg.inputs[1].default_value=.75; softbox(V((-3.6,-3.4,3.6)),c,(2.6,3.2),300,(.97,.98,1)); softbox(V((.6,-4.4,2.2)),c,(1.6,2.6),70,(.97,.98,1)); softbox(V((0,.3,5.0)),c,(2.6,2.0),120)
    if k=='piece':   # la fenetre et les rubans de lumiere : derriere, a gauche, au plafond
        softbox(pos(0,420,-690),c,(4.2,2.4),170); softbox(pos(-700,300,-300),c,(2.2,2.8),150); softbox(pos(330,1060,-640),c,(4.5,.35),150); softbox(pos(945,1060,-100),c,(.35,4.0),120)
    if k=='feu': softbox(pos(905,175,-190),V((0,0,1.3)),(1.9,1.7),260); softbox(pos(880,40,-250),V((0,0,.8)),(1.4,.5),40)
    if k=='lum':
        p=bpy.data.lights.new('c','POINT'); p.energy=2.2; p.shadow_soft_size=.08; o=bpy.data.objects.new('c',p); bpy.context.scene.collection.objects.link(o); o.location=G@V((0,-.26,2.04))
def emission(corps_=0,yeux=0):
    """allume ou eteint les matieres lumineuses"""
    for n,m_ in bpy.data.materials.items():
        on={'lum':corps_,'lumd':corps_,'coeur':corps_,'marque':corps_,'oeil':yeux,'blanc':corps_}.get(n.split('.')[0])
        if on is None: continue
        for nd in m_.node_tree.nodes:
            if nd.type=='EMISSION':
                if 'e0' not in nd: nd['e0']=nd.inputs[1].default_value
                nd.inputs[1].default_value=nd['e0']*on
            if nd.type=='BSDF_PRINCIPLED' and n.startswith('coeur'):
                l=nd.inputs['Emission Strength'].links
                if l: mu=l[0].from_node; mu['e0']=mu.get('e0',mu.inputs[1].default_value); mu.inputs[1].default_value=mu['e0']*on
def tire(nom,z,spp):
    s=bpy.context.scene; s.render.film_transparent=True; s.render.image_settings.color_mode='RGBA'
    render(f'{OUT}/{nom}.exr',z['w'],z['h'],spp)
def lire(nom):
    import OpenEXR
    c=OpenEXR.File(f'{OUT}/{nom}.exr').channels(); k=list(c)[0]; a=c[k].pixels if len(c)==1 else np.stack([c[q].pixels for q in 'RGBA'],-1); return np.ascontiguousarray(a).astype(np.float32)
def cou_tete(m,P,rt):
    T=P['T']; t=lambda p:T@V(p); H=P['tete']; a=t((0,.020,2.335)); b=H@V((0,.055,-.105)); n=9
    for i in range(n):
        p,q=a.lerp(b,i/n),a.lerp(b,(i+1)/n); r=.047-.0010*i; lathe([(0,r*.80),(.14,r),(.46,r),(.56,r*.84),(.92,r*.84),(1,r*.78)],p,q,m['acier' if i%2 else 'gun'],72)
    for s in(-1,1):
        for q in range(5):
            an=.35+q*.52; tube([t((s*math.sin(an)*.088,.018-math.cos(an)*.078,2.328)),a.lerp(b,.45)+V((s*math.sin(an)*.062,-math.cos(an)*.058,0)),H@V((s*math.sin(an)*.050,.045-math.cos(an)*.052,-.100)),H@V((s*math.sin(an)*.046,.050-math.cos(an)*.045,-.06))],.0072 if q%2==0 else .0054,m['cable'] if q%2==0 else m['poli'],res=12)
        verin(t((s*.105,.075,2.30)),H@V((s*.050,.095,-.075)),.0085,m,.5)
    tete(m,H,rt,eye_open=P.get('oeil',.62),regard=P.get('regard',(0,0)))
def pose_piece(yaw=0,pitch=.13):
    P=pose_base(); P['aureole']=False; P['oeil']=.66
    P['tete']=Matrix.Translation((0,-.052,2.690))@Matrix.Rotation(yaw,4,'Z')@Matrix.Rotation(pitch,4,'X')@Matrix.Scale(1.27,4); return P
def ajoute(f):
    av=set(bpy.data.objects); f(); ob=[o for o in bpy.data.objects if o not in av]
    bpy.context.view_layer.update()
    for o in ob: o.matrix_world=G@o.matrix_world
    return ob
def camvis(obs,v):
    for o in obs: o.visible_camera=v
