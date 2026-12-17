"""Regarder le cadrage sans attendre : python pres_essai.py brouillon sanscorps [couche]  ->  o/pres_brouillon/essai_<couche>.exr"""
from pres_lib import *
t0=time.time(); reset(); m=tout(); world(top=(.36,.385,.43),bot=(.05,.053,.060)); P,cp,tt,base,c=monter_pres(m); oeil_pres(); print('monte',round(time.time()-t0),flush=True)
H=Matrix.Translation((0,-.052,2.690))@Matrix.Scale(1.27,4)@Matrix.Translation((0,.155,.030)); au=ajoute(lambda:aureole(m,H,tour=.9995))
for k in [a for a in sys.argv[1:] if a in COUCHES] or ['metal']:
    allume(k); tire_pres('essai_'+k,96); print('tot',k,round(time.time()-t0),flush=True)
