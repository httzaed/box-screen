"""Les images de mouv_rendu.py -> skip/pied.webp, main.webp, coeur.webp, salut.webp (images cote a cote, 5 couches l une sous l autre)
et skip/pasaa.webp, pasab.webp... (une image de la danse par fichier). « brouillon » : prend o/brouillon."""
import numpy as np,cv2,os,sys
src=open('planche.py').read(); exec(src[:src.index('CW,CH=geo')].replace("geo=json.load(open(O+'geo.json')); ",''))
if 'brouillon' in sys.argv: O='o/brouillon/'
ZONES=dict(pied=(125,400,7),main=(85,115,8),coeur=(262,320,10),salut=(180,400,13)); NDANSE=70; NENTRE=64; DL,DH=520,779      # comme mouv_lib.py et danse_lib.py
def image(n,i):
    """5 couches d une image, la cape moins teintee par le feu (comme planche.py)"""
    p=f'{n}_{i}_'; c=couches(p,lumi(lire(p+'lum')),((2,6,18),.55)); k=1-.62*np.clip(lire(p+'cape')[:,:,3],0,1); f=c[2].astype(np.float32)/255
    c[2]=(np.clip((f**2.2)*k,0,1)**(1/2.2)*255+.5).astype(np.uint8); return c
la=lambda n,N:all(os.path.exists(f'{O}{n}_{i}_cape.exr') for i in range(N))
for n,(l,h,N) in ZONES.items():
    if not la(n,N): print(n,': il manque des images, je le laisse'); continue
    J=list(range(N))
    if all(os.path.exists(f'{O}{n}_{i}i_cape.exr') for i in range(N-1)): J=[k for i in range(N-1) for k in (i,f'{i}i')]+[N-1]      # le pied : avec ses images d entre-deux
    P=np.zeros((h*5,l*len(J)),np.uint8)
    for i,j in enumerate(J):
        for q,c in enumerate(image(n,j)): P[q*h:(q+1)*h,i*l:(i+1)*l]=c
    cv2.imwrite(D+n+'.webp',P,[cv2.IMWRITE_WEBP_QUALITY,90]); print(n,P.shape,os.path.getsize(D+n+'.webp')//1024,'Ko')
if la('pas',NDANSE):
    t=0
    for i in range(NDANSE):
        f=D+'pas'+chr(97+i//26)+chr(97+i%26)+'.webp'; cv2.imwrite(f,np.vstack(image('pas',i)),[cv2.IMWRITE_WEBP_QUALITY,88]); t+=os.path.getsize(f)
    print('danse',NDANSE,'images',t//1024,'Ko')
    if all(os.path.exists(f'{O}pas_{i}i_cape.exr') for i in range(NENTRE)):                       # les images d entre-deux, apres les autres : la page attend la derniere (pascli.webp)
        for i in range(NENTRE): cv2.imwrite(D+'pas'+chr(97+i//26)+chr(97+i%26)+'i.webp',np.vstack(image('pas',f'{i}i')),[cv2.IMWRITE_WEBP_QUALITY,88])
        print('entre-deux',NENTRE,'images')
    else: print('entre-deux : il en manque, je les laisse')
else: print('danse : il manque des images, je la laisse')
CR=(1,2,4,5,7,8); HL,HH=150,174                                                              # la tete qui hoche : 6 hauteurs x 14 angles, 6 couches (la derniere : les yeux), comme tete.webp
if all(os.path.exists(f'{O}hoche_{c}_{i}_oeil.exr') for c in CR for i in range(14)):
    T=np.zeros((HH*36,HL*14),np.uint8)
    for j,c in enumerate(CR):
        for i in range(14):
            q=f'hoche_{c}_{i}_'; oe=lumi(lire(q+'oeil')); r=couches(q,np.clip(lumi(lire(q+'yeux'))-oe,0,None),((1.2,3),.4))+[enc(halo(oe,(1.3,4,9),.9))]
            for n in range(6): T[(n*6+j)*HH:(n*6+j+1)*HH,i*HL:(i+1)*HL]=r[n]
    cv2.imwrite(D+'hoche.webp',T,[cv2.IMWRITE_WEBP_QUALITY,90]); print('hoche',T.shape,os.path.getsize(D+'hoche.webp')//1024,'Ko')
else: print('hoche : il manque des images, je la laisse')
