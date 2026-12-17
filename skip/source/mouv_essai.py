"""Essai rapide, sans toucher aux vraies images : python mouv_essai.py danse:0 danse:8 pied:6 ... -> o/piece/e_<nom>_<image>.exr"""
import sys,resource; from mouv_lib import *
reset(); t0=time.time(); m=tout(); world(top=(.36,.385,.43),bot=(.05,.053,.060)); lampes('base'); emission(1,1)
for a in sys.argv[1:]:
    n,i=a.split(':'); i=int(i); z,P=(DANSE,POSES[i]) if n=='danse' else (zone_px(*MOUV[n][0]),MOUV[n][1][i])
    ob=monter_pose(m,P,n=='danse'); camera_zone(z); tire(f'e_{n}_{i}',z,8)
    enlever(ob)
    print('tot',a,round(time.time()-t0),resource.getrusage(resource.RUSAGE_SELF).ru_maxrss//1024,flush=True)
