import os; os.environ['OPENCV_IO_ENABLE_OPENEXR']='1'
import cv2, numpy as np, sys, OpenEXR
def lire(p):
    c=OpenEXR.File(p).channels(); k=list(c)[0]
    a=c[k].pixels if len(c)==1 else np.stack([c[q].pixels for q in ('R','G','B')],-1)
    return np.ascontiguousarray(a[:,:,:3][:,:,::-1]).astype(np.float32)
def aces(x):
    a,b,c,d,e=2.51,.03,2.43,.59,.14; return np.clip((x*(a*x+b))/(x*(c*x+d)+e),0,1)
def dev(src,dst,exp=1.0,bloom=.045,grain=.006,vig=.25,q=92,coin=False,yeux=None,duo=None):
    im=lire(src)
    if yeux: import yeux as Y; im=Y.teinte(im,yeux,duo)
    im=im*exp; h,w=im.shape[:2]
    sm=cv2.resize(np.minimum(im,14),(w//4,h//4),interpolation=cv2.INTER_AREA); br=np.maximum(sm-.75,0); g=0
    for s,k in((w/4*.006,.5),(w/4*.02,.3),(w/4*.06,.2)): g=g+k*cv2.GaussianBlur(br,(0,0),s)
    im=im+bloom*10*cv2.resize(g,(w,h),interpolation=cv2.INTER_LINEAR)*.35
    y,x=np.mgrid[0:h,0:w].astype(np.float32); r=((x/w-.5)**2+(y/h-.5)**2)*2; im*=(1-vig*r)[:,:,None]
    if coin: e=np.exp(-((x/w)/.26)**4-((y/h-.90)/.26)**4); lu=cv2.GaussianBlur(im.mean(2),(0,0),9); im*=(1/(1+e*9*lu))[:,:,None]
    o=aces(im*.85); o=np.where(o<=.0031308,o*12.92,1.055*np.power(np.maximum(o,1e-6),1/2.4)-.055)
    n=np.random.default_rng(1).normal(0,grain,(h,w,1)).astype(np.float32); o=np.clip(o+n,0,1)
    o=(o*255+.5).astype(np.uint8); cv2.imwrite(dst,o,[cv2.IMWRITE_JPEG_QUALITY,q] if dst.endswith('jpg') else []); return o
if __name__=='__main__': dev(sys.argv[1],sys.argv[2],*[float(a) for a in sys.argv[3:]])
