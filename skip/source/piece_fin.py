from piece_lib import *
CORPS=zone(-.90,.90,-.06,2.56); TETE=zone(-.30,.34,2.26,3.00); AUR=zone(-.58,.58,2.12,3.26)
reset(); t0=time.time(); m=tout(); world(top=(.36,.385,.43),bot=(.05,.053,.060)); P,cp,tt,base=monter(m)
def cam(z):
    for o in list(bpy.data.objects):
        if o.type=='CAMERA': bpy.data.objects.remove(o)
    camera_zone(z)
def fait(n): return os.path.exists(f'{OUT}/{n}.exr')
def coeur_lampe(e):
    p=bpy.data.lights.new('c','POINT'); p.energy=e; p.shadow_soft_size=.08; o=bpy.data.objects.new('c',p); bpy.context.scene.collection.objects.link(o); o.location=G@V((0,-.26,2.04))
# --- corps (la tete invisible mais elle fait son ombre)
c=poser_tete(m,P,tt,base,math.radians(-15),.15); camvis(tt+c,False); cam(CORPS)
for k in('base','piece','feu','lum'):
    if fait('c_'+k): continue
    lampes(k); emission(1 if k=='lum' else 0,0); tire('c_'+k,CORPS,160); print('tot corps',k,time.time()-t0,flush=True)
# --- la cape seule (masque) : le feu de la cheminee la teinte moins
if not fait('c_cape'):
    cape=[o for o in cp if any(sl.material and sl.material.name.startswith('lame') for sl in o.material_slots)]
    for o in cp+tt+c: o.is_holdout=o not in cape
    lampes('base'); emission(0,0); tire('c_cape',CORPS,8)
    for o in cp+tt+c: o.is_holdout=False
# --- aureole, seule
tous=cp+tt+c; caches=[o for o in tous]
for o in caches: o.hide_render=True
H=Matrix.Translation((0,-.052,2.690))@Matrix.Scale(1.27,4)@Matrix.Translation((0,.155,.030)); au=ajoute(lambda:aureole(m,H,tour=.9995)); cam(AUR)
for k in('base','piece','feu','lum'):
    if fait('a_'+k): continue
    lampes(k); 
    for o in au:
        if any(s.material and s.material.name.startswith('blanc') for s in o.material_slots): o.hide_render=True
    emission(1 if k=='lum' else 0,0); tire('a_'+k,AUR,128)
from bpy_extras.object_utils import world_to_camera_view as w2c
bpy.context.view_layer.update(); s=bpy.context.scene; R=.315-.0482
def px(a):
    v=w2c(s,s.camera,G@H@V((R*math.sin(a),-.0062,R*math.cos(a)))); return [v.x*AUR['w'],(1-v.y)*AUR['h']]
json.dump(dict(corps=CORPS,tete=TETE,aur=AUR,anneau=[px(i/72*2*math.pi) for i in range(72)],centre=px(0) and [w2c(s,s.camera,G@H@V((0,-.0062,0))).x*AUR['w'],(1-w2c(s,s.camera,G@H@V((0,-.0062,0))).y)*AUR['h']]),open(OUT+'/geo.json','w')); print('tot aureole',time.time()-t0,flush=True)
for o in au: bpy.data.objects.remove(o)
for o in cp+tt:
    o.hide_render=False
for o in cp: o.is_holdout=True
camvis(tt,True); cam(TETE)
for j,p in enumerate(PITCH):
    for i,y in enumerate(YAWS):
        if all(fait(f'h_{j}_{i}_{k}') for k in('base','piece','feu','yeux')): continue
        poser_tete(m,P,tt,base,y,p)
        for k in('base','piece','feu','yeux'):
            lampes(k if k!='yeux' else 'rien')
            if k=='piece': coeur_lampe(1.3)
            emission(1 if k=='yeux' else 0,1 if k=='yeux' else 0); tire(f'h_{j}_{i}_{k}',TETE,72 if k!='yeux' else 48)
        bpy.ops.outliner.orphans_purge(do_recursive=True) if False else None
        print('tot tete',j,i,round(time.time()-t0),flush=True)
print('tot FINI')
