"""Rend les petits mouvements, la danse (pas) et la tete qui hoche (hoche) (o/piece/<nom>_<image>_<couche>.exr). Se reprend ou il s est arrete.
python mouv_rendu.py            tout, en qualite finale
python mouv_rendu.py brouillon  vite fait (dans o/brouillon)
python mouv_rendu.py pas pied   seulement ces mouvements"""
import sys
BR='brouillon' in sys.argv; LOT=next((tuple(map(int,a.split('/'))) for a in sys.argv[1:] if '/' in a),(1,1)); VOULUS=[a for a in sys.argv[1:] if a!='brouillon' and '/' not in a]   # LOT : 2/4 = la deuxieme part sur quatre (mouv_vite.py)
from mouv_lib import *
if BR: OUT=OUT.replace('piece','brouillon'); os.makedirs(OUT,exist_ok=True)
def tire(nom,z,spp):
    s=bpy.context.scene; s.render.film_transparent=True; s.render.image_settings.color_mode='RGBA'; render(f'{OUT}/{nom}.exr',z['w'],z['h'],max(6,spp//6) if BR else spp)
TOUT=[(n,i,zone_px(*MOUV[n][0]),P) for n in MOUV for i,P in enumerate(MOUV[n][1])]+[('pied',f'{i}i',zone_px(*MOUV['pied'][0]),P) for i,P in enumerate(PIED_I)]+[('pas',i,DANSE,P) for i,P in enumerate(POSES)]+[('pas',f'{i}i',DANSE,P) for i,P in enumerate(POSES_I)]
TOUT=[t for t in TOUT if (not VOULUS or t[0] in VOULUS) and not os.path.exists(f'{OUT}/{t[0]}_{t[1]}_cape.exr')]
TOUT=TOUT[LOT[0]-1::LOT[1]]
reset(); t0=time.time(); m=tout(); world(top=(.36,.385,.43),bot=(.05,.053,.060)); print('tot',len(TOUT),'images a faire',flush=True)
for q,(n,i,z,P) in enumerate(TOUT):
    d=n=='pas'; ob=monter_pose(m,P,d)
    for o in list(bpy.data.objects):
        if o.type=='CAMERA': bpy.data.objects.remove(o)
    camera_zone(z)
    for k,spp in (('base',72),('piece',72),('feu',72),('lum',48)): lampes(k); emission(1 if k=='lum' else 0,1 if k=='lum' and d else 0); tire(f'{n}_{i}_{k}',z,spp)
    cape=[o for o in ob if any(sl.material and sl.material.name.startswith('lame') for sl in o.material_slots)]
    for o in ob: o.is_holdout=o not in cape
    lampes('base'); emission(0,0); tire(f'{n}_{i}_cape',z,6); enlever(ob)
    e=time.time()-t0; print('tot',n,i,f'{q+1}/{len(TOUT)}','reste environ',round(e/(q+1)*(len(TOUT)-q-1)/60),'min',flush=True)
# La tete qui hoche : les hauteurs entre celles de tete.webp (une hauteur de piece_fin.py = 3 crans), sous les 14 angles
HOCHE=[(c,i) for c in(1,2,4,5,7,8) for i in range(14) if (not VOULUS or 'hoche' in VOULUS) and not os.path.exists(f'{OUT}/hoche_{c}_{i}_oeil.exr')]
HOCHE=HOCHE[LOT[0]-1::LOT[1]]
if HOCHE:
    t0=time.time(); P,cp,tt,base_=monter(m)
    for o in list(bpy.data.objects):
        if o.type=='CAMERA': bpy.data.objects.remove(o)
    for o in cp: o.is_holdout=True
    z=zone(-.30,.34,2.26,3.00); camera_zone(z)
    for q,(c,i) in enumerate(HOCHE):
        poser_tete(m,P,tt,base_,YAWS[i],PITCH[0]+(PITCH[1]-PITCH[0])*c/3)
        for k in('base','piece','feu','yeux','oeil'):
            lampes(k if k in('base','piece','feu') else 'rien')
            if k=='piece': l=bpy.data.lights.new('c','POINT'); l.energy=1.3; l.shadow_soft_size=.08; o=bpy.data.objects.new('c',l); bpy.context.scene.collection.objects.link(o); o.location=G@V((0,-.26,2.04))
            emission(1 if k=='yeux' else 0,1 if k in('yeux','oeil') else 0); tire(f'hoche_{c}_{i}_{k}',z,72 if k in('base','piece','feu') else 48)
        enlever([]); e=time.time()-t0; print('tot hoche',c,i,f'{q+1}/{len(HOCHE)}','reste environ',round(e/(q+1)*(len(HOCHE)-q-1)/60),'min',flush=True)
print('tot FINI')
