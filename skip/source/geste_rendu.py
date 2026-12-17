"""Rend les images du geste (o/piece/g_<image>_<couche>.exr). Se reprend ou il s est arrete. Environ 30 minutes."""
from geste_lib import *
reset(); t0=time.time(); m=tout(); world(top=(.36,.385,.43),bot=(.05,.053,.060)); cp=monte_corps(m); camera_zone(ZG); print('tot corps',len(POSES),'images',flush=True)
cape=[o for o in cp if any(sl.material and sl.material.name.startswith('lame') for sl in o.material_slots)]
ordre=sorted(range(len(POSES)),key=lambda i:(i%4!=0,i))
for i in ordre:
    if os.path.exists(f'{OUT}/g_{i}_cape.exr'): continue
    ob=ajoute(lambda:bras(m,POSES[i]))
    for k,n in(('base',56),('piece',56),('feu',56),('lum',40)): lampes(k); emission(1 if k=='lum' else 0,0); tire(f'g_{i}_{k}',ZG,n)
    for o in cp+ob: o.is_holdout=o not in cape
    lampes('base'); emission(0,0); tire(f'g_{i}_cape',ZG,6)
    for o in cp+ob: o.is_holdout=False
    for o in ob: bpy.data.objects.remove(o)
    print('tot image',i,round(time.time()-t0),flush=True)
print('tot FINI')
