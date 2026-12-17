"""Un coin de l image finale, en vraie taille, pour juger la finesse : python pres_coin.py x0 y0 x1 y1 [spp]"""
from pres_lib import *
b=tuple(int(a) for a in sys.argv[1:5]); spp=int(sys.argv[5]) if len(sys.argv)>5 else 48
t0=time.time(); reset(); m=tout(); world(top=(.36,.385,.43),bot=(.05,.053,.060)); P,cp,tt,base,c=monter_pres(m); oeil_pres()
for k in COUCHES: allume(k); tire_pres('coin_'+k,spp,b)
print('tot',round(time.time()-t0))
