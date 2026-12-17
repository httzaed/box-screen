"""Le geste de Skip : il balaie sa main devant lui (bras de gauche a l ecran). Le corps sans ce bras est construit une
seule fois ; le bras est refait a chaque image, par cinematique inverse (longueurs fixes : les pieces viennent du cache)."""
from piece_lib import *
import inspect
_s=inspect.getsource(corps.skip)
for a,b in (("        membre('bras',","        if s>0: membre('bras',"),("articulation(e,cx,.044,.090,m);","(articulation(e,cx,.044,.090,m) if s>0 else None);"),("; main(w,","; s>0 and main(w,"),("        tube([t((s*.20,.145","        if s>0: tube([t((s*.20,.145")):
    assert _s.count(a)==1,a; _s=_s.replace(a,b)
exec(_s,corps.__dict__); import piece_lib; piece_lib.skip=skip=corps.skip
P0=pose_piece(0); C0=P0['T']@V((-.305,.006,2.196)); E0,W0=V(P0['coude'][0]),V(P0['poignet'][0]); L1=(E0-C0).length; L2=(W0-E0).length
def ik(w,pole):
    v=w-C0; d=min(v.length,(L1+L2)*.995); u=v.normalized(); w=C0+u*d; a=(L1*L1-L2*L2+d*d)/(2*d); h=math.sqrt(max(L1*L1-a*a,0)); p=V(pole); p=(p-u*p.dot(u)).normalized(); return C0+u*a+p*h,w
REPOS=dict(w=W0,pole=E0-(C0+W0)/2,d=V((-.04,-.10,-1)),p=V((.80,-.55,0)),c=(.42,.62,.56),po=(.40,.34,.30),av=V((-.80,-.55,0)))
def bras(m,Q):
    e,w=ik(V(Q['w']),Q['pole']); T=P0['T']; t=lambda p:T@V(p); s=-1; c=C0
    membre('bras',c.lerp(e,.12),c.lerp(e,.94),V(Q['av']),m,.0028); membre('avant',e.lerp(w,.06),e.lerp(w,.985),V(Q['av']),m,.0028)
    cx=(c-e).cross(w-e); cx=cx.normalized() if cx.length>.01 else V((s,0,0)); articulation(e,cx,.044,.090,m)
    main(w,Q['d'],Q['p'],m,Q['c'],.10,Q['po'],1,1.12); dos=(e-(c+w)/2).normalized()
    tube([t((s*.20,.145,2.15)),c+V((0,.110,-.07)),c.lerp(e,.55)+V((0,.078,0)),e+dos*.062,e.lerp(w,.35)+dos*.060],.0075,m['cable'])
PM=D/U                                        # pixels d image par metre
DX,DY,GW,GH=-80,75,352,277                    # la zone du geste dans l image du corps (piece_fin.py), en pixels
ZG=dict(x0=-.90+DX/PM,x1=-.90+(DX+GW)/PM,z1=2.56-DY/PM,z0=2.56-(DY+GH)/PM,w=GW,h=GH)
GA=dict(w=V((.02,-.50,1.86)),pole=V((-1,.1,-1)),d=V((.12,-.10,1)),p=V((0,-1,.05)),c=(.06,.10,.10),po=(.20,.18,.14),av=V((-.5,-.8,.2)))
GB=dict(w=V((-.42,-.60,1.90)),pole=V((-1,.1,-1)),d=V((-.06,-.10,1)),p=V((0,-1,.05)),c=(.04,.07,.07),po=(.16,.14,.12),av=V((-.5,-.8,.2)))
GC=dict(w=V((-.82,-.42,1.88)),pole=V((-.6,.1,-1)),d=V((-.34,-.12,1)),p=V((-.1,-1,.05)),c=(.05,.08,.08),po=(.16,.14,.12),av=V((-.5,-.8,.2)))
GD=dict(w=V((-.72,-.46,1.66)),pole=V((-.6,.2,-1)),d=V((-.80,-.55,.10)),p=V((.05,-.15,1)),c=(.10,.16,.16),po=(.20,.20,.16),av=V((-.3,-.6,.7)))
def melange(a,b,f):
    r={}
    for k in a:
        if isinstance(a[k],tuple): r[k]=tuple(x+(y-x)*f for x,y in zip(a[k],b[k]))
        else:
            r[k]=V(a[k]).lerp(V(b[k]),f)
            if k!='w': r[k]=V(a[k]).normalized().lerp(V(b[k]).normalized(),f).normalized()
    return r
def monte_corps(m):
    P,cp,tt,base=monter(m); c=poser_tete(m,P,tt,base,math.radians(-15),.15); return cp+tt+c

# Les images du geste : lever (0 a 7), balayer (7 a 16), tendre la main (16 a 19), puis redescendre (19 a 25)
def entre(a,b,n): return [melange(a,b,i/n) for i in range(1,n)]
def doux(a,b,c,i,n):
    """de a a c en passant par b, sans a-coup"""
    f=i/n; return melange(melange(a,b,f*2),melange(b,c,f*2-1),0 if f<.5 else 1) if abs(f-.5)>.5 else melange(a,b,f*2) if f<.5 else melange(b,c,f*2-1)
POSES=[REPOS]+entre(REPOS,GA,7)+[GA]+[doux(GA,GB,GC,i,9) for i in range(1,9)]+[GC]+entre(GC,GD,3)+[GD]+entre(GD,REPOS,7)
