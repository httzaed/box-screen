"""Les images du geste -> skip/geste.webp (26 images cote a cote, 5 couches l une sous l autre), comme planche.py"""
import numpy as np,cv2,os,sys
src=open('planche.py').read(); exec(src[:src.index('CW,CH=geo')].replace("geo=json.load(open(O+'geo.json')); ",''))
from pathlib import Path
N=26; W,H=352,277; P=np.zeros((H*5,W*N),np.uint8); manque=[]
for i in range(N):
    j=i
    while not os.path.exists(f'{O}g_{j}_cape.exr'): j-=1
    if j!=i: manque.append(i)
    c=couches(f'g_{j}_',lumi(lire(f'g_{j}_lum')),((2,6,18),.55)); cm=lire(f'g_{j}_cape'); k=1-.62*np.clip(cm[:,:,3],0,1)
    fe=c[2].astype(np.float32)/255; c[2]=(np.clip((fe**2.2)*k,0,1)**(1/2.2)*255+.5).astype(np.uint8)
    for n in range(5): P[n*H:(n+1)*H,i*W:(i+1)*W]=c[n]
dest=sys.argv[1] if len(sys.argv)>1 else '../geste.webp'; cv2.imwrite(dest,P,[cv2.IMWRITE_WEBP_QUALITY,90]); print(P.shape,os.path.getsize(dest),'manque',manque)
corps=cv2.imread('../corps.webp')[:,:,1]
for n,k in enumerate(('metal','piece','feu','lum','forme')):
    a=corps[n*615+75:n*615+75+H,0:W-80].astype(int); b=P[n*H:(n+1)*H,80:W].astype(int); print(k,'ecart moyen avec le corps au repos',round(float(np.abs(a-b).mean()),2))
