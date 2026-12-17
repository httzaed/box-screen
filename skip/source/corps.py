from tete import *
from mathutils import Euler
def prof(Z,*T): return [PC(Z,t,extrapolate=True) for t in T]
def champ(g,Z,W,Fr,B,n=2.2,C=None,close=True):
    """distance, angle*0.1 et |x| pour un volume donne par sa silhouette"""
    w_,f_,b_=prof(Z,W,Fr,B); zz=np.clip(g.az,Z[0],Z[-1]); w,f,b=[np.maximum(q(zz),.004).astype(np.float32)[None,None,:] if i!=1 else q(zz).astype(np.float32)[None,None,:] for i,q in enumerate((w_,f_,b_))]
    ax=np.abs(g.x); D=np.where(g.y<0,-f,b); F=((ax/w)**n+(np.abs(g.y)/D)**n)**(1/n)-1
    G=np.gradient(F,g.res); gm=np.sqrt(sum(q*q for q in G)); d=np.clip(F/np.maximum(gm,1.5),-.2,.2)
    if close: d=np.maximum(d,np.maximum(g.az-Z[-1],Z[0]-g.az)[None,None,:])
    return d.astype(np.float32),(np.arctan2(g.x,-g.y)*U).astype(np.float32),ax
def coque(d,reg,off,th=.005,k=.0022): return smax(np.abs(d-(off-th))-th,reg,k)
def fibres(d,u,z,depth,pas=.012,inc=.15):
    rib=np.abs(((u+z*inc)/pas)%1-.5)*pas; h=pas/2; return d+depth+(h-np.sqrt(np.maximum(0,h*h-rib*rib)))
def sillon(p,q,d,niv,l=.0012,k=.0012): return sub(p,np.maximum(np.abs(q)-l,-(d-niv)),k)
def sortie(g,L,m,M,nom):
    for key,ls in L.items():
        if ls:
            q=ls.d if isinstance(ls,Acc) else ls[0]
            if not isinstance(ls,Acc):
                for e in ls[1:]: q=np.minimum(q,e)
            g.mesh(q,m[key],nom+key,M)
            if isinstance(ls,Acc): ls.d=None
def cadre(p0,p1,front):
    z=(V(p1)-V(p0)).normalized(); f=V(front); y=-(f-z*f.dot(z)).normalized(); x=y.cross(z); M=Matrix((x,y,z)).transposed().to_4x4(); M.translation=p0; return M
def turbine(c,ax,R,m,ep=.03,nb=22,light=True):
    """roulement a ailettes : oreille, epaules, hanches, genoux, coudes"""
    c=V(c); ax=V(ax).normalized(); P=lambda q:c+ax*q*ep; E=frame(c,c+ax); k=R
    def ring(r0,r1,z0,z1,mm,sg=128): lathe([(0,r0*k*.985),(.12,r0*k),(.88,r0*k),(1,r0*k*.975),(1,r1*k*1.02),(.88,r1*k),(0,r1*k)],P(z0),P(z1),m[mm],sg,ferme=True)
    ring(1.,.87,.0,.85,'poli'); ring(.85,.74,.0,.62,'gun'); ring(.71,.64,.0,.95,'ti'); ring(.41,.31,.0,1.05,'poli'); ring(.28,.02,.0,.9,'gun'); ring(.16,.01,.5,1.12,'ti',6)
    cb=lambda bm,X:bmesh.ops.create_cube(bm,size=2,matrix=X)
    merge_small([(E@Matrix.Rotation(q/nb*2*math.pi,4,'Z')@Matrix.Translation((.525*k,0,.42*ep))@Matrix.Rotation(.62,4,'X')@Matrix.Diagonal((.118*k,.011*k,.34*ep,1)),cb) for q in range(nb)],m['ti'])
    merge_small([(E@Matrix.Rotation(q/48*2*math.pi,4,'Z')@Matrix.Translation((.795*k,0,.63*ep))@Matrix.Diagonal((.030*k,.008*k,.03*ep,1)),cb) for q in range(48)],m['poli'])
    lathe([(0,.63*k),(1,.63*k)],P(-.4),P(.10),m['noir'],64)
    if light:
        bpy.ops.mesh.primitive_torus_add(major_radius=.682*k,minor_radius=.009*k,major_segments=128,minor_segments=8); o=bpy.context.object; o.data.materials.append(m['lumd']); o.matrix_world=E@Matrix.Translation((0,0,.93*ep))
def verin(a,b,r,m,k=.55):
    a=V(a);b=V(b);v=b-a; rod(a,a+v*k,r,m['gun'],.15,28); lathe([(0,r*1.16),(1,r*1.16)],a+v*(k-.05),a+v*k,m['poli'],28); lathe([(0,r*1.12),(1,r*1.12)],a+v*.05,a+v*.09,m['ti'],28); rod(a+v*k,b,r*.55,m['poli'],.1,24); sphere(b,r*.95,m['ti'],seg=24); sphere(a,r*1.15,m['ti'],seg=24)

# ---------------------------------------------------------------- membre
MEMBRES=dict(
 cuisse=([0,.12,.32,.58,.82,1],[.070,.096,.100,.084,.066,.056],[-.078,-.104,-.112,-.098,-.078,-.062],[.070,.094,.092,.074,.058,.050]),
 tibia=([0,.10,.28,.55,.82,1],[.052,.066,.070,.056,.041,.034],[-.058,-.066,-.066,-.056,-.044,-.036],[.050,.082,.094,.068,.042,.034]),
 bras=([0,.14,.36,.62,.86,1],[.046,.057,.060,.052,.046,.040],[-.050,-.062,-.066,-.056,-.048,-.042],[.048,.060,.062,.052,.045,.040]),
 avant=([0,.12,.30,.58,.84,1],[.042,.056,.060,.048,.036,.030],[-.044,-.056,-.060,-.050,-.037,-.030],[.044,.060,.062,.048,.036,.030]))
def membre(kind,p0,p1,front,m,res=.0021,s=1):
    L=(V(p1)-V(p0)).length; M=cadre(p0,p1,front); T,W,Fr,B=MEMBRES[kind]; R=max(max(W),-min(Fr),max(B))+.016
    Z=[t*L for t in T]
    def champs(g):
        d,u,ax=champ(g,Z,W,Fr,B); z=g.z; au=np.abs(u); O={k_:Acc() for k_ in('ti','acier','gun','poli')}
        q=lambda pts:[(a,b*L) for a,b in pts]
        O['gun'].append(np.maximum(fibres(d,u,z,.011,.0150,.10),np.maximum(.03*L-z,z-.97*L)))
        # avant : deux plaques a arete vive, coupees en biais
        of=.0085-au*.085+np.clip(au-.05,0,1)*.05
        f=poly(au,z,q([(-.03,.075),(.026,.050),(.078,.100),(.104,.215),(.098,.395),(.050,.500),(-.03,.590)])); p=coque(d,f,of,.0062,.0026)
        p=sillon(p,poly(au,z,q([(-.03,.165),(.022,.140),(.060,.185),(.078,.270),(.072,.375),(.036,.455),(-.03,.520)])),d,of-.0026,.0014,.0012); O['ti'].append(p)
        f=poly(au,z,q([(-.03,.625),(.054,.528),(.095,.432),(.094,.600),(.068,.780),(.028,.905),(-.03,.935)])); p=coque(d,f,of-.0035,.0056,.0026)
        for i in range(4): p=sub(p,np.maximum(np.maximum(np.abs(z-(.665+.032*i)*L-.30*au*L)-.0016,np.abs(au-.036)-.018+.0025*i),-(d-of+.0065)),.0012)
        O['acier'].append(p)
        # plaques de cote : deux lames qui se recouvrent
        b1=poly(au,z,q([(.134,.150),(.172,.085),(.222,.120),(.236,.260),(.206,.420),(.156,.520),(.130,.440)])); p=coque(d,b1,.0036,.0052,.0024); p=sillon(p,poly(au,z,q([(.140,.170),(.172,.130),(.206,.165),(.214,.260),(.190,.390),(.148,.480),(.138,.450)])),d,.0012); O['acier'].append(p)
        b2=poly(au,z,q([(.122,.560),(.154,.575),(.212,.462),(.222,.560),(.196,.780),(.156,.880),(.108,.830),(.112,.700)])); O['ti'].append(coque(d,b2,.0018,.0046,.0024))
        # colliers
        for t in(.045,.955): O['poli'].append(smax(np.abs(d+.0045)-.0045,np.abs(z-t*L)-.0075,.0015))
        return {q_:a_.d for q_,a_ in O.items()}
    construire(champs,(-R,-R,.0),(R,R,L),res,m,kind,M,round(L,5))
    # verins et conduites dans le creux arriere
    r=max(B); at=lambda a,t,o:M@V((math.sin(a)*(float(PC(Z,W)(t*L))+o),-math.cos(a)*(float(PC(Z,B if math.cos(a)<0 else [-q for q in Fr])(t*L))+o),t*L))
    for sx in(-1,1):
        verin(at(sx*2.62,.10,-.004),at(sx*2.75,.88,-.004),r*.105,m,.58); tube([at(sx*2.98,t,-.002) for t in(.05,.25,.5,.75,.95)],r*.050,m['cable'])
def articulation(c,ax,R,w,m,cotes=(-1,1)):
    c=V(c);ax=V(ax).normalized(); lathe([(0,R*.80),(.08,R*.93),(.30,R*.93),(.33,R*.78),(.67,R*.78),(.70,R*.93),(.92,R*.93),(1,R*.80)],c-ax*w/2,c+ax*w/2,m['acier'],72)
    for s in cotes: turbine(c+ax*s*w*.47,ax*s,R*.92,m,R*.42,18,False)

# ---------------------------------------------------------------- main fine
def doigt(p,d,ax,ang,lens,r,m):
    p=V(p);d=V(d).normalized();ax=V(ax).normalized()
    for i,(a,L) in enumerate(zip(ang,lens)):
        d=Quaternion(ax,a)@d; q=p+d*L; rr=r*(1-.10*i)
        lathe([(0,rr*.70),(.12,rr*.92),(.88,rr*.92),(1,rr*.70)],p-ax*rr*.98,p+ax*rr*.98,m['poli'],36); lathe([(0,rr*.45),(1,rr*.45)],p-ax*rr*1.10,p+ax*rr*1.10,m['gun'],24)
        if i<len(lens)-1: lathe([(0,rr*.50),(.13,rr*.62),(.17,rr*.94),(.24,rr*1.0),(.60,rr*.90),(.80,rr*.86),(.84,rr*.62),(1,rr*.50)],p,q,m['ti' if i==0 else 'acier'],36)
        else: lathe([(0,rr*.50),(.12,rr*.62),(.16,rr*.92),(.30,rr*.98),(.62,rr*.88),(.80,rr*.70),(.92,rr*.45),(.98,rr*.20),(1,rr*.03)],p,q,m['ti'],36)
        p=q
def main(w,dirn,paume,m,curl,spread=.10,pouce=(.45,.30,.25),s=1,k=1.):
    """paume : direction vers laquelle la paume regarde"""
    w=V(w);z=V(dirn).normalized();n=V(paume);n=(n-z*n.dot(z)).normalized();x=n.cross(z)*s; M=Matrix((x,n,z)).transposed().to_4x4(); M.translation=w; sg=1 if M.determinant()>0 else -1
    lathe([(0,.026*k),(.1,.032*k),(.35,.032*k),(.4,.027*k),(.6,.027*k),(.65,.033*k),(.9,.033*k),(1,.028*k)],w-z*.016*k,w+z*.030*k,m['poli'],64)
    g=Grid((-.06,-.04,.0),(.06,.04,.125),.0016); X,Y,Zz=g.x,g.y,g.z
    d=smin(rbox(X*(1.10-.9*Zz),Y,Zz,(0,0,.068),(.042,.0165,.045),.013),cap(X,Y,Zz,(-.022,.004,.036),(-.046,.006,.060),.014,.012),.012)
    O={'gun':[d+.004],'ti':[],'acier':[]}
    dos=np.maximum(np.maximum(np.abs(X)-.036,np.abs(Zz-.074)-.032),Y-.002); p=smax(np.abs(d-.0005)-.0035,dos+.35*np.abs(X),.002)
    for i in(-1.5,-.5,.5): p=sub(p,np.maximum(np.abs(X-(i+.5)*.0195)-.0011,-(d-.0012)),.001)
    O['ti'].append(p); O['acier'].append(smax(np.abs(d+.0005)-.0030,np.maximum(np.maximum(np.abs(X)-.032,np.abs(Zz-.070)-.030),-Y+.004),.002))
    Mk=M@Matrix.Scale(k,4); sortie(g,O,m,Mk,'main')
    for i,(off,l) in enumerate(((-.0315,.90),(-.0105,1.02),(.0105,.97),(.0310,.80))):
        a=(i-1.5)*spread; dd=z*math.cos(a)+x*math.sin(a); cu=curl[i] if hasattr(curl[0],'__len__') else curl
        doigt(w+(x*off+z*(.1165-.35*abs(off-.0)*.25))*k,dd,dd.cross(n),cu,[.058*l*k,.040*l*k,.036*l*k],.0105*k,m)
    dd=(z*.80-x*.52+n*.30).normalized(); doigt(w+(-x*.046+z*.060+n*.005)*k,dd,dd.cross((n-x*.0).normalized()),pouce,[.046*k,.036*k,.032*k],.0112*k,m)

# ---------------------------------------------------------------- torse
def coeur2d(X,Z,s):
    t=np.linspace(0,2*np.pi,56,endpoint=False); px=16*np.sin(t)**3/17; pz=(13*np.cos(t)-5*np.cos(2*t)-2*np.cos(3*t)-np.cos(4*t))/17*1.02+.10
    return poly(X,Z,np.stack([px,pz],1)*s)
CZ=2.040
def torse(m,T,res=.0027):
    Z=[1.445,1.50,1.575,1.66,1.75,1.86,1.98,2.09,2.19,2.265,2.32,2.385]
    W=[.060,.128,.158,.138,.122,.162,.226,.272,.292,.262,.150,.080]
    Fr=[-.060,-.100,-.118,-.104,-.096,-.130,-.172,-.186,-.168,-.122,-.082,-.062]
    B=[.055,.100,.120,.104,.096,.122,.150,.168,.170,.148,.108,.080]
    def champs(g):
        z=g.z; d,u,ax=champ(g,Z,W,Fr,B,2.35); au=np.abs(u); O={k_:Acc() for k_ in('ti','acier','gun','poli','lumd')}; fr=g.y<0
        H=coeur2d(g.x[:,0,:],(z-CZ)[0],.118)[:,None,:].astype(np.float32); Hb=np.where(fr,H,.2).astype(np.float32)      # coeur vu de face
        O['gun'].append(smax(fibres(d,u,z,.016,.0135,.05),-np.maximum(Hb-.004,-.30-g.y*0),.004))
        # poitrail : grande plaque autour du coeur, coupee en trois
        pec=poly(au,z,[(-.03,2.232),(.020,2.240),(.060,2.262),(.108,2.258),(.130,2.200),(.133,2.110),(.116,2.030),(.088,1.972),(.050,1.925),(.0,1.888),(-.03,1.888)])
        pec=smax(pec,-(Hb-.0290),.003)
        p=coque(d,pec,.0080-au*.02,.0075,.0034); p=sub(p,np.maximum(np.maximum(np.abs(g.x)-.0016,H*0-1),-(d+.02)),.0020)
        p=sub(p,np.maximum(np.abs(z-2.085-.62*(au-.07))-.0016,np.maximum(-(d+.01),.055-au)),.0016)
        p=sillon(p,Hb-.0400,d,.0040,.0015); p=sillon(p,np.maximum(poly(au,z,[(.072,2.110),(.080,2.222),(.106,2.232),(.118,2.190),(.120,2.120)]),-1),d,.0030,.0013)
        O['ti'].append(p)
        # entonnoir : anneaux en forme de coeur, de plus en plus profonds
        for i in range(3): O[('poli','gun','ti')[i]].append(np.where(fr,smax(np.abs(Hb-(.0200-.0175*i))-.0056,np.abs(d+.004+.0150*i)-.0075,.0018),1.))
        # clavicules / col
        for (a,b,o,mm) in((2.270,2.292,.004,'acier'),(2.298,2.318,.002,'ti'),(2.324,2.342,.0,'acier')): O[mm].append(coque(d,np.maximum(a+.12*au-z,z-b-.12*au),o,.005,.0022))
        # flancs et ventre : lames qui se recouvrent
        for i in range(6):
            z0=1.872-.037*i; q=(z-(z0+.42*(.09-au)*np.where(au<.09,1,.35)))/.034; reg=np.maximum(np.maximum((np.abs(q)-.5)*.034+.0018,.0125-au),au-(.150-.006*i)); reg=np.maximum(reg,-(Hb-.034))
            O['ti' if i%2==0 else 'acier'].append(coque(d,reg,.0040-.0060*(q+.5)+.001,.0046,.0020))
        reg=np.maximum(np.abs(u)-.0085,np.abs(((z-1.68)/.027)%1-.5)*.027-.0110); reg=np.maximum(np.maximum(reg,1.69-z),z-1.880); O['poli'].append(coque(d,np.where(fr,reg,1),.0030,.0050,.0018))
        # dos : omoplates, lames, colonne
        om=poly(au,z,[(.196,2.235),(.270,2.250),(.292,2.200),(.292,2.060),(.262,1.985),(.215,2.030),(.184,2.120)]); p=coque(d,om,.0075,.0075,.0034); p=sillon(p,poly(au,z,[(.212,2.215),(.262,2.226),(.276,2.190),(.276,2.070),(.258,2.022),(.222,2.052),(.200,2.122)]),d,.0030); O['ti'].append(p)
        for i in range(7):
            z0=1.985-.042*i; q=(z-(z0+.55*(.23-au)))/.039; reg=np.maximum(np.maximum((np.abs(q)-.5)*.039+.0020,(.160)-au),au-.290); O['acier' if i%2==0 else 'ti'].append(coque(d,reg,.0040-.0060*(q+.5),.0046,.0020))
        reg=np.maximum(np.abs(np.abs(u)-.3142)-.0105,np.abs(((z-1.50)/.031)%1-.5)*.031-.0130); reg=np.maximum(np.maximum(reg,1.52-z),z-2.27); O['poli'].append(coque(d,np.where(fr,1,reg),.0120,.0120,.0024))
        # cotes sous les bras
        cs=poly(au,z,[(.137,2.195),(.178,2.215),(.176,2.110),(.158,2.020),(.138,2.040)]); O['acier'].append(coque(d,cs,.0030,.005,.0026))
        # bassin
        bv=poly(au,z,[(-.03,1.612),(.030,1.622),(.095,1.655),(.120,1.640),(.112,1.585),(.066,1.540),(.030,1.478),(-.03,1.464)]); p=coque(d,bv,.0075,.0070,.0034); p=sillon(p,poly(au,z,[(-.03,1.594),(.026,1.602),(.084,1.630),(.100,1.622),(.092,1.590),(.056,1.554),(.022,1.500),(-.03,1.490)]),d,.0032)
        for zc in(1.575,1.535): p=sub(p,np.maximum(np.abs(z-zc-.30*au)-.0022,-(d+.012)),.0014)
        O['gun'].append(p)
        bh=poly(au,z,[(.130,1.650),(.215,1.668),(.290,1.655),(.290,1.560),(.230,1.500),(.180,1.530),(.128,1.590)]); O['acier'].append(coque(d,bh,.0050,.006,.003))
        # filets de lumiere : bord du coeur
        O['lumd'].append(np.where(fr,np.maximum(np.abs(Hb-.0262)-.0010,np.abs(d+.0030)-.0016),1.))
        O['lumd'].append(np.where(fr,np.maximum(np.maximum(np.abs(g.x)-.0019,np.abs(d+.0012)-.0020),np.maximum(2.150-z,z-2.300)),1.))
        return {q_:a_.d for q_,a_ in O.items()}
    construire(champs,(-.31,-.235,1.43),(.31,.235,2.40),res,m,'torse',T)
    # le coeur
    heart=coeur_mesh(V((0,-.098,CZ+.003)),.094,m['coeur'],T)
    for sx in(-1,1):
        verin(T@V((sx*.085,-.062,1.655)),T@V((sx*.118,-.085,1.835)),.0100,m); verin(T@V((sx*.112,.020,1.655)),T@V((sx*.146,.020,1.860)),.0115,m,.5)
        tube([T@V((sx*.060,.080,1.62)),T@V((sx*.066,.082,1.72)),T@V((sx*.070,.095,1.84)),T@V((sx*.08,.10,1.92))],.0085,m['cable'])
def coeur_mesh(c,s,mat,T):
    def g(x,y,z):
        v=(x*x+2.25*y*y+z*z-1)**3-x*x*z**3-.1125*y*y*z**3; return np.sign(v)*np.abs(v)**(1/3)
    o=sdf_mesh(g,(-1.3,-.9,-1.15),(1.3,.9,1.35),.05,mat,'coeur',T@Matrix.Translation(c)@Matrix.Scale(s,4),3)
    mo=o.modifiers.new('d','DECIMATE'); mo.ratio=.032; mo.use_symmetry=True; mo.symmetry_axis='X'
    dg=bpy.context.evaluated_depsgraph_get(); me=bpy.data.meshes.new_from_object(o.evaluated_get(dg)); o.modifiers.clear(); o.data=me
    me.polygons.foreach_set('use_smooth',np.zeros(len(me.polygons),bool)); me.update(); b=o.modifiers.new('b','BEVEL'); b.width=.012; b.segments=2; b.limit_method='NONE'; return o
def coeur_mat(acc,k=1.):
    s=N('coeur'); co=s.n('ShaderNodeTexCoord').outputs['Object']; lw=s.n('ShaderNodeLayerWeight'); lw.inputs[0].default_value=.45; f=lw.outputs['Facing']
    n=s.noise(co,1.5,3,.5,.6); n2=s.noise(co,5.5,3,.5,1.0)
    core=s.ramp(f,[(0.,1.),(.30,.52),(.65,.22),(1.,.05)]); e=s.math('MULTIPLY',core,s.math('ADD',.10,s.math('ADD',s.math('MULTIPLY',n,.85),s.math('MULTIPLY',n2,.35))))
    deep=tuple(c*c*.8 for c in acc); hot=tuple(c*.55+.45 for c in acc); col=s.mixc(s.ramp(e,[(.10,0.),(.50,1.)]),deep,acc); col=s.mixc(s.ramp(e,[(.75,0.),(1.0,1.)]),col,hot)
    p=s.n('ShaderNodeBsdfPrincipled'); p.inputs['Base Color'].default_value=(*[c*.08 for c in acc],1); p.inputs['Roughness'].default_value=.10; p.inputs['Coat Weight'].default_value=1; p.inputs['Coat Roughness'].default_value=.02
    s.l(col,p.inputs['Emission Color']); s.l(s.math('MULTIPLY',e,1.75*k),p.inputs['Emission Strength']); s.l(p.outputs[0],s.out.inputs[0]); return s.m

# ---------------------------------------------------------------- epaule, pied, cou, aureole, manteau
def epaule(c,s,m,T,res=.0021,k=1.,inc=-.20):
    """coque en lames tournantes, meme dessin que l oreille"""
    g=Grid((-.085,-.165,-.165),(.135,.165,.165),res); X,Y,Z_=g.x,g.y,g.z; r=(.104,.136,.134); d=ell(X,Y,Z_,(0,0,0),r).astype(np.float32)
    rho=np.sqrt(Y*Y+Z_*Z_); al=np.degrees(np.arctan2(Z_,Y)); sw=al-rho*210; O={'ti':[],'acier':[],'poli':[]}; nb=9; a0,da=-75.,31.
    for i in range(nb):
        q=(((sw-a0)%360)/da-i); reg=np.maximum(np.maximum((np.abs(q-.5)-.465)*da*math.pi/180*np.maximum(rho,.02),.050-rho),-X-.052); reg=np.maximum(reg,-(Z_+.085+.30*X))
        off=.001+.0115*np.clip(q,0,1); p=smax(np.abs(d-off+.0055)-.0055,reg,.0024); p=sub(p,np.maximum(np.maximum(np.abs(q-.5)*da*math.pi/180*rho-.0013,np.abs(rho-.095)-.018),-(d-off+.002)),.0012); O['ti' if i%2==0 else 'acier'].append(p)
    M=Matrix.Translation(c)@T.to_3x3().to_4x4()@Matrix.Diagonal((s*k,k,k,1))@Matrix.Rotation(inc,4,'Y')
    for key,ls in O.items():
        if ls:
            q=ls[0]
            for e in ls[1:]: q=np.minimum(q,e)
            o=g.mesh(q,m[key],'epaule',M)
            if s<0: o.data.flip_normals()
    ax=(M.to_3x3()@V((1,0,0))).normalized(); turbine(V(c)+ax*.080*k,ax,.049*k,m,.026*k,20)
def epauliere(c,s,m,T):
    """grandes epaulieres : quatre plaques epaisses qui epousent l epaule et descendent vers l exterieur, l attache de la cape devant"""
    R=T.to_3x3(); C=V(c); q=lambda x,z,y=0: C+R@V((s*x,y,z))
    for i in range(4):
        e=.016*i
        p0=q(-.120+.010*i,.150-.030*i); p1=q(-.010,.205-.028*i); p2=q(.175+e,.135-.040*i); p3=q(.215+e,-.035-.055*i)
        lame((p0,p1,p2,p3),.168+.010*i,m,'ti' if i%2==0 else 'acier',ep=.0085,n=34,seg=(0,.55,1.0),out=(R@V((s*.55,0,1))).normalized())
    for k in(-1,1): lame((q(.040,.175,k*.075),q(.150,.150,k*.090),q(.200,.040,k*.090),q(.218,-.030,k*.085)),.022,m,'poli',ep=.0050,n=20,seg=(0,1.0),out=(R@V((s*.55,0,1))).normalized())
    a=q(.010,.150,-.110); n=(R@V((s*.15,-.75,.65))).normalized()
    lathe([(0,.030),(.25,.032),(.75,.032),(1,.026)],a-n*.006,a+n*.012,m['poli'],48); lathe([(0,.018),(1,.018)],a+n*.012,a+n*.016,m['lum'],48); lathe([(0,.010),(1,.010)],a+n*.016,a+n*.020,m['gun'],32)
    return a
def col(m,T):
    """col haut en lames autour du bas du cou, ouvert devant sur le filet de lumiere"""
    t=lambda p:T@V(p)
    for j,an in enumerate(range(44,317,26)):
        a=math.radians(an); u=V((math.sin(a),-math.cos(a),0)); r0,r1=.118,.080
        b=t((u.x*r0,.018+u.y*r0*.92,2.300)); h=t((u.x*r1*1.08,.018+u.y*r1,2.505))
        lame((b,b.lerp(h,.40)+V((0,0,.01)),h-V((0,0,.03))+(T.to_3x3()@u)*.006,h),.058,m,'ti' if j%2==0 else 'acier',ep=.0040,n=20,seg=(0,1.0),out=(T.to_3x3()@u).normalized())
    for an in(44,316):
        a=math.radians(an); u=V((math.sin(a),-math.cos(a),0)); rod(t((u.x*.122,.018+u.y*.112,2.300)),t((u.x*.086,.018+u.y*.080,2.507)),.0018,m['lum'])
def cou(m,P):
    """le cou (suit la tete) : vertebres, cables, verins, filet de lumiere devant"""
    T=P['T']; t=lambda p:T@V(p); H=P['tete']@ELARGIR; a=t((0,.020,2.335)); b=H@V((0,.055,-.105)); n=9
    for i in range(n):
        p,q=a.lerp(b,i/n),a.lerp(b,(i+1)/n); r=.047-.0010*i; lathe([(0,r*.80),(.14,r),(.46,r),(.56,r*.84),(.92,r*.84),(1,r*.78)],p,q,m['acier' if i%2 else 'gun'],72)
    for s in(-1,1):
        for q in range(5):
            an=.35+q*.52; tube([t((s*math.sin(an)*.088,.018-math.cos(an)*.078,2.328)),a.lerp(b,.45)+V((s*math.sin(an)*.062,-math.cos(an)*.058,0)),H@V((s*math.sin(an)*.050,.045-math.cos(an)*.052,-.100)),H@V((s*math.sin(an)*.046,.050-math.cos(an)*.045,-.06))],.0072 if q%2==0 else .0054,m['cable'] if q%2==0 else m['poli'],res=12)
        verin(t((s*.105,.075,2.30)),H@V((s*.050,.095,-.075)),.0085,m,.5)
    tube([t((0,-.150,2.300)),t((0,-.112,2.335)),a.lerp(b,.40)+V((0,-.052,0)),a.lerp(b,.80)+V((0,-.050,0)),H@V((0,-.010,-.118))],.0026,m['lum'],res=8)
def pied(an,s,m,yaw):
    M=Matrix.Translation((an.x,an.y,0))@Matrix.Rotation(yaw,4,'Z')@Matrix.Diagonal((1.10,1.34,1.10,1)); g=Grid((-.075,-.215,-.002),(.075,.105,.135),.0020); x,y,z=g.x,g.y,g.z
    wy=np.interp(y,[-.21,-.17,-.10,-.02,.06,.10],[.010,.036,.050,.042,.036,.026]); hy=np.interp(y,[-.21,-.15,-.08,-.01,.05,.10],[.018,.038,.062,.095,.088,.050])
    d=((np.abs(x)/wy)**4+(np.maximum(z,0)/hy)**4)**(1/4)-1; d=(d*.032).astype(np.float32)*np.ones_like(z); d=smax(d,np.maximum(-.205-y,y-.095),.008); d=smax(d,.003-z,.002)
    O={'gun':[d+.006],'ti':[],'acier':[],'poli':[]}
    for i,(a,b) in enumerate(((-.212,-.142),(-.138,-.096),(-.092,-.052),(-.048,-.006))):
        reg=np.maximum(np.maximum(a-y-.35*np.abs(x),y-b+.35*np.abs(x)),.011-z); p=smax(np.abs(d+.0015-.0012*i)-.0045,reg,.0020)
        if i==0: p=sub(p,np.maximum(np.abs(x)-.0016,-(d+.004)),.0014)
        O['ti' if i%2==0 else 'acier'].append(p)
    O['acier'].append(smax(np.abs(d)-.0045,np.maximum(.028-y,.011-z),.002)); O['poli'].append(smax(np.abs(d-.001)-.003,np.abs(z-.0055)-.0035,.001)); sortie(g,O,m,M,'pied')
def aureole(m,M,R=.315,tour=.68):
    """anneau derriere la tete : il avance avec le morceau"""
    P=lambda q:M@V((0,q,0)); ax=(M.to_3x3()@V((0,1,0))).normalized(); E=M@Matrix.Rotation(-math.pi/2,4,'X')
    def ring(r0,r1,y0,y1,mm): lathe([(0,r0-.0008),(.2,r0),(.8,r0),(1,r0-.0008),(1,r1+.0008),(.8,r1),(0,r1)],P(y0),P(y1),m[mm],256,ferme=True)
    ring(R,R-.0075,-.006,.008,'poli'); ring(R-.040,R-.0445,-.004,.006,'ti'); ring(R-.0520,R-.0545,-.002,.004,'gun'); ring(R+.0130,R+.0105,-.002,.003,'ti')
    cb=lambda bm,X:bmesh.ops.create_cube(bm,size=2,matrix=X); it=[];jt=[]; n=120
    for q in range(n):
        a=q/n*2*math.pi; X=M@Matrix.Rotation(a,4,'Y')@Matrix.Translation((0,.001,R-.0240))@Matrix.Rotation(.55,4,'Z')
        (it if q%10 else jt).append((X@Matrix.Diagonal((.0046,.0007,.0160 if q%10 else .0200,1)),cb))
    merge_small(it,m['ti']); merge_small(jt,m['poli'])
    for q in range(12):
        a=q/12*2*math.pi; X=M@Matrix.Rotation(a,4,'Y')@Matrix.Translation((0,.001,R+.006)); merge_small([(X@Matrix.Diagonal((.0016,.0020,.0060,1)),cb)],m['poli'])
    arc=lambda r,a0,a1,rr,mm,k=90: tube([M@V((r*math.sin(a0+(a1-a0)*i/k),-.0062,r*math.cos(a0+(a1-a0)*i/k))) for i in range(k+1)],rr,m[mm],res=2,kind='POLY')
    arc(R-.0482,0,2*math.pi*tour,.0017,'lum'); sphere(M@V(((R-.0482)*math.sin(2*math.pi*tour),-.0065,(R-.0482)*math.cos(2*math.pi*tour))),.0060,m['blanc'],seg=24)
    for a0,a1 in((.25,1.05),(2*math.pi-1.05,2*math.pi-.25),(2.2,2.75),(2*math.pi-2.75,2*math.pi-2.2)): arc(R+.030,a0,a1,.0030,'poli',64)
def lame(pts,larg,m,key,ep=.0035,n=40,seg=(.0,.30,.62,1.0),out=V((0,1,0))):
    """longue lame du manteau : nervure au milieu, coupee en segments"""
    from mathutils.geometry import interpolate_bezier
    P=interpolate_bezier(*[V(p) for p in pts],n+1)
    for a,b in zip(seg,seg[1:]):
        bm=bmesh.new(); R=[]; i0,i1=int(a*n),int(b*n)
        for i in range(i0,i1+1):
            t=i/n; d=(P[min(i+1,n)]-P[max(i-1,0)]).normalized(); sd=d.cross(out).normalized(); nr=sd.cross(d).normalized()
            w=larg*(.55+.75*math.sin(math.pi*min(1,t*.80+.10)))*(1 if t<.93 else max(.12,(1-t)/.07)); e=.06
            if i in(i0,i1) and 0<t<1: w*=.93
            p=P[i]+(d*.004 if i==i0 and i0 else V((0,0,0)))-(d*.004 if i==i1 and i1<n else V((0,0,0)))
            R.append([bm.verts.new(p+sd*w*x+nr*y) for x,y in((-.5,0),(-.46,ep),(-.06,ep*2.6),(0,ep*3.1),(.06,ep*2.6),(.46,ep),(.5,0),(0,ep*.6))])
        for A,B in zip(R,R[1:]):
            for j in range(8): bm.faces.new((A[j],A[(j+1)%8],B[(j+1)%8],B[j]))
        bm.faces.new(R[0][::-1]); bm.faces.new(R[-1]); bmesh.ops.recalc_face_normals(bm,faces=bm.faces[:]); me=bpy.data.meshes.new('lame'); bm.to_mesh(me); bm.free(); finish(me,28)
        o=link(bpy.data.objects.new('lame',me),m[key]); mo=o.modifiers.new('b','BEVEL'); mo.width=.0010; mo.segments=2; mo.limit_method='ANGLE'; mo.angle_limit=.6

def pose_base():
    P=dict(T=Matrix.Identity(4)); P['hanche']=[(-.112,.005,1.505),(.112,.005,1.505)]; P['genou']=[(-.150,-.045,.835),(.140,-.005,.835)]; P['cheville']=[(-.172,.035,.125),(.150,.060,.125)]; P['yaw']=[-.30,.16]
    P['T']=Matrix.Translation((0,0,1.50))@Matrix.Rotation(-.030,4,'Y')@Matrix.Rotation(.035,4,'Z')@Matrix.Translation((0,0,-1.50))
    P['coude']=[(-.410,.060,1.772),(.440,.020,1.758)]; P['poignet']=[(-.428,-.030,1.420),(.505,-.150,1.440)]; P['av_bras']=[(-.80,-.55,0),(.70,-.72,0)]
    P['main']=[dict(d=(-.04,-.10,-1),p=(.80,-.55,0),c=(.42,.62,.56),po=(.40,.34,.30)),dict(d=(.12,-.26,-1),p=(-.55,-.85,0),c=(.08,.13,.11))]
    P['tete']=Matrix.Translation((0,-.052,2.690))@Euler((.02,0,0)).to_matrix().to_4x4()@Matrix.Scale(1.27,4); P['manteau']=manteau_debout; return P
def skip(m,P,rt=.0013,rc=.0027,rm=.0021):
    T=P['T']; t=lambda p:T@V(p); R3=T.to_3x3()
    torse(m,T,rc)
    for s in(-1,1):
        k=(s+1)//2; h,g_,a=[V(P[q][k]) for q in('hanche','genou','cheville')]; fr=V((s*.22,-1,0)); pl=(g_-h).normalized()+(g_-a).normalized()
        if pl.length>.12: fr=pl.normalized()
        membre('cuisse',h.lerp(g_,.06),h.lerp(g_,.955),fr,m,rm); tf=(g_-h).normalized()+(g_-a).normalized(); tf=tf.normalized() if tf.length>.12 else V((math.sin(P['yaw'][k]),-1,0)); membre('tibia',g_.lerp(a,.045),g_.lerp(a,.985),tf,m,rm)
        ax=V((s,(math.sin(P['yaw'][k])*s*.5) if pl.length<=.12 else 0,0)).normalized(); articulation(g_,ax,.056,.118,m); articulation(a+V((0,0,.004)),ax,.036,.080,m)
        sphere(h+V((-s*.005,0,.012)),.070,m['gun']); turbine(h+V((s*.062,.004,.045)),V((s,0,.10)),.052,m,.024,22)
        Q_=cadre(h,h-(g_-h),fr).to_3x3()
        for i_,(a_,ln) in enumerate(((-58,.285),(-22,.330),(16,.345),(54,.320))):
            an=math.radians(a_); o_=Q_@V((s*math.cos(an),math.sin(an),0)); up=Q_@V((0,0,1)); p0=h+Q_@V((s*(.020+math.cos(an)*.070),.010+math.sin(an)*.090,.075)); p3=p0+Q_@V((s*math.cos(an)*.062,math.sin(an)*.070,-ln)); lame((p0,p0+o_*.040-up*.02,p3+o_*.012+up*.12,p3),.082,m,'ti' if i_%2==0 else 'acier',n=24,seg=(0,.42,1.0),out=o_)
        g=Grid((-.05,-.04,-.07),(.05,.04,.065),.0018); d=smax(ell(g.x,g.y,g.z,(0,.036,-.004),(.046,.062,.066)),-ell(g.x,g.y,g.z,(0,.044,-.004),(.046,.062,.066)),.002); d=sub(d,np.abs(np.abs(g.x)-.018-.1*g.z)-.0012+(g.y>.0),.001); o_r=cadre(g_,g_+((a-h).normalized()*-1),fr); g.mesh(d,m['ti'],'rotule',o_r@Matrix.Translation((0,-.060,0)))
        pied(a,s,m,P['yaw'][k])
        c=t((s*.305,.006,2.196)); e,w=[V(P[q][k]) for q in('coude','poignet')]; sphere(c,.078,m['gun']); lathe([(0,.060),(.4,.060),(.45,.066),(.9,.066),(1,.060)],t((s*.235,.004,2.195)),c,m['acier'],64)
        membre('bras',c.lerp(e,.12),c.lerp(e,.94),V(P['av_bras'][k]),m,rm); membre('avant',e.lerp(w,.06),e.lerp(w,.985),V(P['av_bras'][k]),m,rm)
        cx=(c-e).cross(w-e); cx=cx.normalized() if cx.length>.01 else V((s,0,0)); articulation(e,cx,.044,.090,m); epaule(c+R3@V((s*.004,0,-.010)),s,m,T,rm,.74); attache=epauliere(c,s,m,T)
        if P['manteau']: tube([attache+(R3@V((s*.02,.01,-.01))),attache+(R3@V((s*.06,.12,-.03))),t((s*.30,.165,2.262))],.0060,m['poli'],res=12)
        h_=P['main'][k]; main(w,h_['d'],h_['p'],m,h_['c'],h_.get('sp',.10),h_.get('po',(.30,.22,.18)),h_.get('s',-s),h_.get('k',1.12))
        tube([t((s*.20,.145,2.15)),c+V((s*.0,.110,-.07)),c.lerp(e,.55)+V((0,.078,0)),e+V((0,.062,.0)),e.lerp(w,.35)+V((0,.060,0))],.0075,m['cable'])
    cou(m,P); H=P['tete']                                       # plus de col() : Hedi l a trouve horrible (17 decembre)
    tete(m,H,rt,eye_open=P.get('oeil',.50),regard=P.get('regard',(0,0)))
    if P.get('aureole',True): aureole(m,H@Matrix.Translation((0,.155,.030))@Matrix.Rotation(.0,4,'X'),tour=P.get('tour',.68))
    if P.get('aureole',True):
        for a_ in(math.pi,): d_=V((math.sin(a_),0,math.cos(a_))); C=V((0,.155,.030)); rod(H@(C+d_*.085+V((0,-.02,0))),H@(C+d_*.2640),.0040,m['poli'])
    if P['manteau']:
        for s in(-1,1):
            for i in range(9):
                f=i/8; x0=.040+.290*f; p0=t((s*x0,.180-.085*f*f,2.225+.010*math.sin(math.pi*f)-.030*f)); p0,p1,p2,p3=P['manteau'](s,f,p0)
                lame((p0,p1,p2,p3),.092,m,'lame2' if i%2 else 'lame1',n=44,seg=(.0,(.22,.31,.26,.35)[i%4],(.50,.62,.56,.67)[i%4],(.80,.87,.78,.84)[i%4],1.0))
            lame((t((s*.03,.195,2.262)),t((s*.13,.205,2.290)),t((s*.24,.150,2.290)),t((s*.345,.070,2.262))),.060,m,'acier',n=24,seg=(0,.5,1.0),out=V((0,.6,1)))
def manteau_debout(s,f,p0):
    p3=V((s*(.085+.590*f),.47-.20*f,.050+.10*f*f)); return p0,p0+V((s*(.015+.05*f),.130,-.42)),p3+V((-s*(.020+.11*f),-.02,.72)),p3
def manteau_genou(s,f,p0):
    p3=V((s*(.10+.85*f),1.12-.42*f,.020+.012*(1-f))); return p0,p0+V((s*(.02+.06*f),.17,-.36)),p3+V((-s*(.05+.22*f),-.48+.1*f,.10)),p3
def pose_genou():
    """un genou a terre, la main tendue vers Phospho"""
    P={}; P['T']=Matrix.Translation((0,0,-.775))@Matrix.Translation((0,0,1.5))@Matrix.Rotation(.13,4,'X')@Matrix.Translation((0,0,-1.5)); P['hanche']=[(-.112,.005,.730),(.112,.005,.730)]
    P['genou']=[(-.140,.085,.085),(.175,-.640,.835)]; P['cheville']=[(-.150,.770,.110),(.180,-.575,.128)]; P['yaw']=[math.pi,.05]
    P['coude']=[(-.385,-.270,1.020),(.455,-.300,1.065)]; P['poignet']=[(-.300,-.590,.825),(.300,-.610,.985)]; P['av_bras']=[(-.7,-.3,.6),(.75,-.3,.6)]
    P['main']=[dict(d=(.0,-1,-.80),p=(-.10,-.65,.78),c=(.14,.20,.18),sp=.11,po=(.15,.2,.2)),dict(d=(-.42,-.55,-.62),p=(-.25,.35,-.85),c=(.22,.40,.35),sp=.10)]
    P['tete']=P['T']@Matrix.Translation((0,-.075,2.668))@Euler((.36,0,-.40)).to_matrix().to_4x4()@Matrix.Scale(1.27,4); P['manteau']=manteau_genou; P['axe_genou']=True; P['oeil']=1.0; P['regard']=(-.42,.10); return P
def tout(acc=PINK,**kw):
    m=mats2(acc); m['coeur']=coeur_mat(acc); return m
