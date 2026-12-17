"""Apercu d une image de pres, coloriee comme le fera la page : python pres_voir.py [dossier] [prefixe] [couleur hex] -> /tmp/pres_voir.png"""
import numpy as np,cv2,sys,os,OpenEXR
d=sys.argv[1] if len(sys.argv)>1 else 'o/pres_brouillon'; pre=sys.argv[2] if len(sys.argv)>2 else 'essai_'; hexa=sys.argv[3] if len(sys.argv)>3 else '2bff88'; dest=sys.argv[4] if len(sys.argv)>4 else '/tmp/pres_voir.png'
def lire(n):
    c=OpenEXR.File(f'{d}/{pre}{n}.exr').channels(); k=list(c)[0]; a=c[k].pixels if len(c)==1 else np.stack([c[q].pixels for q in 'RGBA'],-1); return np.ascontiguousarray(a).astype(np.float32)
Y=lambda a:a[:,:,0]*.30+a[:,:,1]*.45+a[:,:,2]*.25
T=np.array([(int(hexa[i:i+2],16)/255)**2.2 for i in (0,2,4)]); T=T/T.max()
me=lire('metal'); al=np.clip(me[:,:,3],0,1); pi=Y(lire('piece')); co=Y(lire('cote')); lu=np.max(lire('lum')[:,:,:3],2); ye=np.max(lire('yeux')[:,:,:3],2)
g=Y(me)**1.15*.75+pi*.30; t=pi*.25+co*.9
def halo(x,s,k): return x+sum(cv2.GaussianBlur(np.clip(x-.4,0,4),(0,0),q)*k/(i+1) for i,q in enumerate(s))
e=me.shape[1]/640
L=halo(lu,(2*e,6*e,16*e),.6)+halo(ye,(1.5*e,5*e,12*e),.9)
rgb=g[:,:,None]+t[:,:,None]*T+L[:,:,None]*(T*.75+.25)
x=rgb*.6*6/6; x=np.clip(x*(2.51*x+.03)/(x*(2.43*x+.59)+.14),0,1)**(1/2.2)
x=x*np.maximum(al,np.clip(L,0,1))[:,:,None]
cv2.imwrite(dest,(x[:,:,::-1]*255).astype(np.uint8)); print(dest,x.shape)
