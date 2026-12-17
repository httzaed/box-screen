from piece_lib import *
TETE=zone(-.30,.34,2.26,3.00)
reset(); t0=time.time(); m=tout(); world(top=(.36,.385,.43),bot=(.05,.053,.060)); P,cp,tt,base=monter(m)
for o in cp: o.is_holdout=True
camera_zone(TETE); lampes('rien')
for j,p in enumerate(PITCH):
    for i,y in enumerate(YAWS):
        if os.path.exists(f'{OUT}/h_{j}_{i}_oeil.exr'): continue
        poser_tete(m,P,tt,base,y,p); emission(0,1); tire(f'h_{j}_{i}_oeil',TETE,32); print('tot oeil',j,i,round(time.time()-t0),flush=True)
print('tot FINI OEIL')
