from mat2 import *
from scipy.interpolate import PchipInterpolator as PC
U=.1
# silhouette de la tete, ligne par ligne (de face et de profil)
ZT=[-.180,-.174,-.155,-.122,-.085,-.045, .000, .030, .060]
WT=[ .018, .033, .0475,.0600,.0690,.0750,.0785,.0810,.0825]
FT=[-.064,-.0800,-.0880,-.0890,-.0905,-.0935,-.0905,-.0965,-.0950]
BT=[-.044,-.034,-.008, .030, .060, .092, .135, .172, .200]
CT=[-.050,-.050,-.040,-.024,-.008, .004, .016, .032, .052]
Z1,H1=.060,.136      # au-dessus de Z1 : dome
w_,f_,b_,c_=[PC(ZT,t,extrapolate=True) for t in(WT,FT,BT,CT)]
NF,NB=2.02,2.12
def surf(u,z,off=0.,s=1):
    """point de la surface de la tete : u = angle * 0.1 (0 devant, .157 oreille, .314 derriere)"""
    th=u/U; sn,cs=math.sin(th),math.cos(th); zr=z; z=min(z,Z1); w,c=float(w_(z)),float(c_(z)); D=(c-float(f_(z))) if cs>0 else (float(b_(z))-c); n=NF if cs>0 else NB
    e=(max(0,zr-Z1)/H1)**n
    R=((1-e)**(1/n))*((abs(sn)/w)**n+(abs(cs)/D)**n)**(-1/n)+off
    return V((s*R*sn,c-R*cs,zr))
def poly(u,z,P,r=.0):
    """distance 2D a un polygone (iq)"""
    P=np.array(P,np.float32); d=None; sgn=None
    for i in range(len(P)):
        a=P[i];b=P[i-1]; ex,ey=b-a; wx=u-a[0];wy=z-a[1]
        t=np.clip((wx*ex+wy*ey)/(ex*ex+ey*ey+1e-12),0,1); q=(wx-ex*t)**2+(wy-ey*t)**2
        d=q if d is None else np.minimum(d,q)
        c1=z>=a[1];c2=z<b[1];c3=ex*wy>ey*wx; fl=(c1&c2&c3)|(~c1&~c2&~c3)
        sgn=np.where(fl,-1.,1.).astype(np.float32) if sgn is None else np.where(fl,-sgn,sgn)
    return sgn*np.sqrt(d)-r
def sillon2(p,cut,dd): return sub(p,np.maximum(cut,-dd),.0008)
class Acc:
    def __init__(s): s.d=None
    def append(s,v): s.d=np.array(v,np.float32) if s.d is None else np.minimum(s.d,v,out=s.d)
    def __bool__(s): return s.d is not None
class Grid:
    def __init__(s,lo,hi,res):
        s.lo,s.res=lo,res; s.n=[int((hi[i]-lo[i])/res)+1 for i in range(3)]
        ax=[(lo[i]+res*np.arange(s.n[i])).astype(np.float32) for i in range(3)]
        s.x,s.y,s.z=ax[0][:,None,None],ax[1][None,:,None],ax[2][None,None,:]; s.az=ax[2]
    def mesh(s,d,mat,name,M=None,smooth=1):
        d=np.broadcast_to(d,s.n).astype(np.float32).copy(); d[0]=d[-1]=1;d[:,0]=d[:,-1]=1;d[:,:,0]=d[:,:,-1]=1
        v,t,_,_=marching_cubes(d,0.0,spacing=(s.res,)*3); v=v+np.array(s.lo)
        if smooth:
            from scipy.sparse import coo_matrix,diags
            e=np.concatenate([t[:,[0,1]],t[:,[1,2]],t[:,[2,0]]]); e=np.concatenate([e,e[:,::-1]])
            A=coo_matrix((np.ones(len(e)),(e[:,0],e[:,1])),shape=(len(v),)*2).tocsr();A.data[:]=1
            L=diags(1/np.maximum(np.asarray(A.sum(1)).ravel(),1))@A
            for _ in range(smooth): v=v+.5*(L@v-v); v=v-.52*(L@v-v)
        me=bpy.data.meshes.new(name); me.vertices.add(len(v)); me.vertices.foreach_set('co',v.astype(np.float32).ravel())
        t=t[:,::-1]; me.loops.add(t.size); me.loops.foreach_set('vertex_index',t.astype(np.int32).ravel()); me.polygons.add(len(t)); me.polygons.foreach_set('loop_start',np.arange(0,t.size,3,dtype=np.int32))
        me.polygons.foreach_set('use_smooth',np.ones(len(t),bool)); me.update(); me.validate()
        o=bpy.data.objects.new(name,me); link(o,mat)
        if M is not None:o.matrix_world=M
        return o
import os, hashlib
def construire(fn,lo,hi,res,m,nom,M,cle='',vox=7e6,smooth=1):
    """calcule fn(grille) -> {matiere: distance} tranche par tranche, garde les maillages sur disque"""
    h=hashlib.md5((open(__file__).read()+(open('corps.py').read() if not nom.startswith('tete') and os.path.exists('corps.py') else '')+repr((lo,hi,res,nom,cle))).encode()).hexdigest()[:14]; f=f'cache/{nom}_{h}.npz'; out={}
    if os.path.exists(f):
        D=np.load(f); ks=sorted({k[2:] for k in D.files}); out={k:(D['v_'+k],D['t_'+k]) for k in ks}
    else:
        n=[int((hi[i]-lo[i])/res)+1 for i in range(3)]; par=max(8,int(vox/(n[0]*n[1]))); z0=0; acc={}
        while z0<n[2]-1:
            z1=min(n[2]-1,z0+par); a=max(0,z0-3); b=min(n[2]-1,z1+3)
            g=Grid((lo[0],lo[1],lo[2]+a*res),(hi[0],hi[1],lo[2]+b*res+res*.5),res); r=fn(g)
            for k,d in r.items():
                if d is None: continue
                d=np.broadcast_to(d,g.n)[:,:,z0-a:z1-a+1].astype(np.float32).copy(); d[0]=d[-1]=1; d[:,0]=d[:,-1]=1
                if z0==0: d[:,:,0]=1
                if z1==n[2]-1: d[:,:,-1]=1
                if d.min()>=0 or d.max()<=0: continue
                v,t,_,_=marching_cubes(d,0.0,spacing=(res,)*3); v=v+np.array([lo[0],lo[1],lo[2]+z0*res]); A=acc.setdefault(k,[[],[],0]); A[0].append(v); A[1].append(t+A[2]); A[2]+=len(v)
            del r,g; z0=z1
        from scipy.sparse import coo_matrix,diags
        for k,(vs,ts,_) in acc.items():
            v=np.concatenate(vs); t=np.concatenate(ts); q=np.round(v/(res*1e-3)).astype(np.int64); _,i0,inv=np.unique(q,axis=0,return_index=True,return_inverse=True); v=v[i0]; t=inv.ravel()[t]; t=t[(t[:,0]!=t[:,1])&(t[:,1]!=t[:,2])&(t[:,0]!=t[:,2])]
            e=np.concatenate([t[:,[0,1]],t[:,[1,2]],t[:,[2,0]]]); e=np.concatenate([e,e[:,::-1]]); A=coo_matrix((np.ones(len(e)),(e[:,0],e[:,1])),shape=(len(v),)*2).tocsr();A.data[:]=1; L=diags(1/np.maximum(np.asarray(A.sum(1)).ravel(),1))@A
            for _ in range(smooth): v=v+.5*(L@v-v); v=v-.52*(L@v-v)
            out[k]=(v.astype(np.float32),t[:,::-1].astype(np.int32))
        np.savez(f,**{'v_'+k:a[0] for k,a in out.items()},**{'t_'+k:a[1] for k,a in out.items()})
    ob=[]
    for k,(v,t) in out.items():
        me=bpy.data.meshes.new(nom+k); me.vertices.add(len(v)); me.vertices.foreach_set('co',v.ravel()); me.loops.add(t.size); me.loops.foreach_set('vertex_index',t.ravel()); me.polygons.add(len(t)); me.polygons.foreach_set('loop_start',np.arange(0,t.size,3,dtype=np.int32)); me.polygons.foreach_set('use_smooth',np.ones(len(t),bool)); me.update(); me.validate()
        o=bpy.data.objects.new(nom+k,me); link(o,m[k]); ob.append(o)
        if M is not None: o.matrix_world=M
    return ob
HUB=(.160,-.016)
def tete(m,M,res=.0013,eye_open=.50,glow=True,regard=(0,0)):
    def champs(g):
        x,y,z=g.x,g.y,g.z; ax=np.abs(x); zz=np.clip(g.az,ZT[0],Z1); up=(np.maximum(g.az-Z1,0)/H1).astype(np.float32)[None,None,:]
        w,f,b,c=[q(zz).astype(np.float32)[None,None,:] for q in(w_,f_,b_,c_)]
        dy=y-c; front=dy<0; D=np.where(front,c-f,b-c); n=np.where(front,NF,NB).astype(np.float32)
        F=((ax/w)**n+(np.abs(dy)/D)**n+up**n)**(1/n)-1; over=(ZT[0]-g.az)[None,None,:]
        G=np.gradient(F,res); gm=np.sqrt(sum(q*q for q in G)); d=np.clip(F/np.maximum(gm,2.),-.06,.06); d=np.maximum(d,over); del G,gm,F
        u=(np.arctan2(ax,-dy)*U).astype(np.float32)
        k=.0016
        def plate(reg,off,th=.0055,k=k): return smax(np.abs(d-(off-th))-th,reg,k)
        L={k_:Acc() for k_ in('ti','acier','gun','poli','lumd','marque')}
        # --- coque interieure, rainuree fin
        rib=np.abs(((u+z*.42)/.0078)%1-.5)*.0078
        core=smax(d+.0150,-(np.sqrt(np.maximum(0,.0039**2-rib*rib))-.0039+0*d)+d+.0150,.0004)  # faisceaux ronds
    
        L['gun'].append(core)
        # --- masque : front en chevron
        fp=plate(poly(u,z,[(-.02,.0430),(0,.0400),(.0090,.0470),(.030,.0620),(.062,.0705),(.092,.0655),(.103,.0740),(.092,.0960),(.060,.1090),(.024,.1130),(0,.1110),(-.02,.1110)]),.0020)
        fp=sillon2(fp,np.abs(poly(u,z,[(-.03,.0640),(0,.0610),(.026,.0745),(.060,.0815),(.084,.0800),(.074,.0930),(.050,.1000),(.02,.1035),(-.03,.1035)]))-.0009,d+.0005)
        def tr(cx,h,w): return np.maximum(-(x-cx+w*.5),(x-cx-w*.5)*h/math.hypot(h,w)+np.abs(z-.0855)*w/math.hypot(h,w)) if False else np.maximum(cx-w*.5-x,((x-cx-w*.5)*h+np.abs(z-.0835)*w)/math.hypot(h,w))
        xo,zo=x,z; x=x/1.5; z=.0835+(z-.0835)/1.5
        mk=np.minimum(np.minimum(tr(-.0105,.0062,.0095),tr(.0008,.0062,.0095)),np.maximum(np.abs(x-.0098)-.0013,np.abs(z-.0835)-.0062))*1.5; x,z=xo,zo; mk=np.maximum(mk,y)
        fp=sub(fp,np.maximum(mk-.0006,-(d-.0002)),.0006); L['marque'].append(np.maximum(np.abs(d-.0007)-.0005,mk+.0002)); L['ti'].append(fp); del fp
        # arcades : longues lames qui filent vers les tempes
        br=poly(u,z,[(.0100,.0470),(.0140,.0545),(.032,.0625),(.062,.0665),(.094,.0625),(.128,.0480),(.1380,.0350),(.116,.0395),(.088,.0505),(.060,.0548),(.034,.0515),(.0185,.0445)])
        L['poli'].append(plate(br,.0056,.0060,.0022))
        # nez : arete fine
        ns=poly(u,z,[(-.02,.0370),(.0058,.0350),(.0068,.012),(.0085,-.028),(.0135,-.046),(.0105,-.0535),(0,-.0565),(-.02,-.0565)])
        nh=.0012+.0078*np.clip((.034-z)/.076,0,1)**1.35-u*.38
        L['ti'].append(smax(np.abs(d-nh+.007)-.007,ns,.0026))
        # pommettes
        ck=poly(u,z,[(.0135,.004),(.026,-.0075),(.052,-.0115),(.078,-.003),(.098,.018),(.119,.023),(.117,.000),(.100,-.026),(.074,-.047),(.044,-.062),(.020,-.0560),(.0150,-.030)])
        p=plate(ck,.0030,.0060,.0020); p=sub(p,np.maximum(np.abs(poly(u,z,[(.030,-.020),(.056,-.024),(.086,-.004),(.102,.004),(.092,-.022),(.068,-.039),(.042,-.0515),(.027,-.0470)]))-.0009,-(d+.0012)),.0008); L['ti'].append(p)
        ew=surf(.0530,.0155,0); er=np.sqrt((ax-float(ew.x))**2+(z-float(ew.z))**2)
        L['gun'].append(smax(smax(np.abs(d+.0075)-.0020,poly(u,z,[(.012,.020),(.014,.040),(.034,.052),(.062,.058),(.092,.053),(.118,.036),(.100,.016),(.078,-.006),(.050,-.0145),(.022,-.010)]),.001),.0262-er,.002))
        # sous l oeil : fine lame polie
        L['poli'].append(plate(poly(u,z,[(.024,-.0035),(.050,-.0095),(.078,.0005),(.094,.0195),(.089,.0195),(.074,.0045),(.050,-.0060),(.026,-.0005)]),.0046,.004,.0010))
        # bas du visage : un masque lisse, levres closes, coins a peine releves
        lo=poly(u,z,[(-.02,-.0592),(.0120,-.0568),(.0205,-.0584),(.0440,-.0645),(.0580,-.0725),(.0590,-.100),(.0540,-.126),(.0500,-.148),(.0400,-.1680),(-.02,-.1735)])
        ga=lambda c,w_s: np.exp(-((z-c)/w_s)**2)
        zm=-.0985+2.6*u*u; um=np.clip(1-(u/.0310)**2,0,1)
        rel=.0012*np.exp(-((z-zm)/.0090)**2)*um
        rel=rel-.0022*ga(-.1185,.0060)*np.exp(-(u/.022)**2)+.0042*ga(-.1440,.0150)*np.exp(-(u/.024)**2)-.0009*np.exp(-(u/.0026)**2)*ga(-.0790,.0090)
        h_lo=.0012-u*.006+rel
        p=smax(np.abs(d-h_lo+.0068)-.0068,lo,.0024)
        gr=np.maximum(np.abs(z-zm)-.0046,u-.0230)
        p=sub(p,np.maximum(np.maximum(gr,np.abs(((x+.0021)/.0042)%1-.5)*.0042-.0009),-(d-h_lo+.0032)),.0007)   # grille de la bouche
        L['lumd'].append(np.maximum(np.maximum(gr+.0010,np.abs(d-h_lo+.0034)-.0007),y))
        mj=np.maximum(np.abs(u-.0385-.10*(z+.10))-.0009,z+.0930)                                              # joints de la machoire mobile
        p=sub(p,np.maximum(mj,-(d-h_lo+.0030)),.0011)
        p=sub(p,np.maximum(np.abs(poly(u,z,[(.0455,-.074),(.0525,-.081),(.0530,-.104),(.0475,-.124),(.0450,-.100)]))-.0008,-(d-h_lo+.0018)),.0009)
        L['ti'].append(p)
        # machoire
        jw=poly(u,z,[(.0608,-.0720),(.074,-.0605),(.104,-.044),(.130,-.044),(.140,-.066),(.130,-.092),(.108,-.114),(.088,-.138),(.072,-.160),(.0500,-.1660),(.0535,-.148),(.0572,-.127),(.0620,-.100)])
        win=poly(u,z,[(.070,-.077),(.100,-.0585),(.121,-.0585),(.124,-.069),(.104,-.090),(.072,-.112)],.0006)
        L['ti'].append(plate(smax(jw,-win,.0016),.0012,.0060,.0020))
        L['gun'].append(smax(smax(np.abs(d+.0075)-.0016,win-.002,.001),-(np.abs(((z+u*.5)/.0050)%1-.5)*.0050-.0012),.0006))
        ph=np.degrees(np.arctan2(z-.035,-(y-.050)))      # 0 devant, 90 dessus, 180 derriere
        front_l=np.maximum(.1155-z-.0035*np.clip((ax-.02)/.03,0,1),.094-z+.0*ax)+np.clip(ax-.030,0,1)*-.62; top=np.where(y<.05,front_l,np.maximum(front_l-(y-.05)*1.6*np.clip((.0700-ax)/.02,0,1),-.030-z)).astype(np.float32)
        # --- eventail de lames autour du moyeu d oreille
        hu,hz=u-HUB[0],z-HUB[1]; rho=np.sqrt(hu*hu+hz*hz); al=np.degrees(np.arctan2(hz,hu))     # 0 = vers l arriere, 90 = vers le haut
        sw=al-rho*150+4
        nb=10; a0,da=-70.,20.5
        for i in range(nb):
            q=(sw-(a0+da*i))/da; lim=[.058,.080,.112,.140,.150,.142,.128,.116,.106,.098][i]
            reg=np.maximum(np.maximum((np.abs(q-.5)-.455)*da*math.pi/180*np.maximum(rho,.02),.0385-rho),rho-lim+.00*al)
            reg=np.maximum(reg,poly(u,z,[(.123,.020),(.1405,.032),(.1385,.0545),(.100,.0655),(.1035,.083),(.080,.110),(.2,.19),(.4,.19),(.4,-.12),(.15,-.12),(.15,-.04),(.12,.010)]))
            reg=np.maximum(reg,-top-.0030+np.clip(ax-.0785,-1,0)*0)                 # laisse la place aux bandes du crane
            off=.0005+.0062*np.clip(q,0,1)
            pl=smax(np.abs(d-off+.0042)-.0042,reg,.0014)
            pl=sub(pl,np.maximum(np.maximum(np.abs(q-.5)*da*math.pi/180*rho-.0010,np.abs(rho-lim*.62)-lim*.16),-(d-off+.0018)),.0009)
            L['ti' if i%2==0 else 'acier'].append(pl)
        # --- crane : crete centrale en vertebres + bandes longues
        seg=np.abs(((ph-30)/8.2)%1-.5)-.5+.075; L['poli'].append(smax(np.maximum(top,np.abs(x)-.0085-.00*z),np.maximum(np.abs(d-.0010)-.0075,seg*.018),.0016))
        for (a,bb,off,cuts,mm) in((.0120,.0310,.0016,(58,97,131),'ti'),(.0345,.0530,.0002,(44,80,116,150),'acier'),(.0565,.0760,.0000,(62,104),'ti')):
            reg=np.maximum(np.maximum(a-ax,ax-bb),top)
            for q in cuts: reg=np.maximum(reg,(.62-np.abs(ph-q-(ax-.02)*260))*.0026)
            pl=plate(reg,off,.0052); pl=sub(pl,np.maximum(np.maximum(np.abs(ax-(a+bb)/2)-.0010,np.sin(np.radians(ph*9))*.002),-(d-off+.0012)),.0009)
            for (q0,q1) in {'.012':((68,90),(104,124)),'.034':((86,110),),'.056':((70,97),(111,136))}[str(a)[1:] and '.%03d'%int(a*1000)]:
                cx=(a+bb)/2; hw=(bb-a)/2-.0036; rr=.0026; px=np.maximum(np.abs(ax-cx)-hw+rr,0); pp=np.maximum((np.abs(ph-(q0+q1)/2-(ax-cx)*260)-(q1-q0)/2)*.0026+rr,0); wn=np.sqrt(px*px+pp*pp)-rr
                pl=smax(pl,-wn,.0014); pass
                sl=np.abs(((ph-(ax-cx)*260+d*900)/3.1)%1-.5)*3.1*.0026; L['acier'].append(np.maximum(np.maximum(sl-.0020,wn-.0006),np.abs(d-off+.0075)-.0035)); L['lumd'].append(np.maximum(np.maximum(wn+.0012,np.abs(d-off+.0120)-.0008),np.abs(ax-cx)-.0016))
            L[mm].append(pl)
        # filets de lumiere au fond des joints
        if glow:
            L['lumd'].append(np.maximum(np.maximum(np.abs(d+.0125)-.0012,np.abs(ax-.0345)-.0008),np.maximum(top+.004,np.maximum(38-ph,ph-150)*.002)))
        return {q_:a_.d for q_,a_ in L.items()}
    construire(champs,(-.106,-.122,-.205),(.106,.222,.222),res,m,'tete_',M,glow)
    T=lambda p:M@V(p); R=M.to_3x3()
    # --- yeux : objectif, bagues, diaphragme, paupiere
    for s in(-1,1):
        e=surf(.0530,.0165,-.0190,s); fd=V((s*.25+regard[0],-1,-.02+regard[1])).normalized(); E=frame(e,e+fd)@Matrix.Scale(1.02,4); P=lambda q:T(e+fd*q*1.02)
        lathe([(0,.0220),(.55,.0220),(.60,.0205),(.80,.0205),(.84,.0185),(.84,.0165),(.50,.0150),(.5,.001)],P(-.010),P(.0085),m['gun'],96)
        for r0,r1,z0,z1,mm in((.0268,.0226,-.002,.0090,'acier'),(.0312,.0272,.001,.0122,'gun'),(.0278,.0270,.004,.0132,'poli')): lathe([(0,r0),(.8,r0),(1,r0-.0006),(1,r1+.0006),(.8,r1),(0,r1)],P(z0),P(z1),m[mm],96,ferme=True)
        it=[(M@E@Matrix.Rotation(q/32*2*math.pi,4,'Z')@Matrix.Translation((.0291,0,.0124))@Matrix.Diagonal((.0012,.0004,.0006,1)),lambda bm,X:bmesh.ops.create_cube(bm,size=2,matrix=X)) for q in range(32)]; merge_small(it,m['poli'])
        for an in(28,62,90,118,152):
            an=math.radians(an); A=E@V((math.cos(an)*.0215,math.sin(an)*.0215,.0115)); B=E@V((math.cos(an)*.0335,math.sin(an)*.0335,.0118)); rod(T(A),T(A.lerp(B,.55)),.0015,m['ti'],.15,16); rod(T(A.lerp(B,.5)),T(B),.0009,m['poli'],.1,12)
        it=[]
        for q in range(40): it.append((M@E@Matrix.Rotation(q/40*2*math.pi,4,'Z')@Matrix.Translation((.0207,0,.0010))@Matrix.Diagonal((.0011,.0007,.0045,1)),lambda bm,X:bmesh.ops.create_cube(bm,size=2,matrix=X)))
        merge_small(it,m['poli'],'crans')
        lathe([(0,.0158),(1,.0158),(1,.0146),(.2,.0120),(0,.0118)],P(.0002),P(.0062),m['poli'],96,ferme=True)
        # lames du diaphragme
        bm=bmesh.new()
        for q in range(9):
            X=Matrix.Rotation(q/9*2*math.pi,4,'Z'); vs=[(.0070,-.0030,.0022),(.0135,-.0052,.0034),(.0140,.0060,.0036),(.0086,.0052,.0026)]
            lo=[bm.verts.new(X@V(v)) for v in vs]; hi=[bm.verts.new(X@(V(v)+V((0,0,.0006)))) for v in vs]; bm.faces.new(hi); bm.faces.new(lo[::-1])
            for a_ in range(4): bm.faces.new((lo[a_],lo[(a_+1)%4],hi[(a_+1)%4],hi[a_]))
        bm.normal_update(); me=bpy.data.meshes.new('iris'); bm.to_mesh(me); bm.free(); o=link(bpy.data.objects.new('iris',me),m['acier']); o.matrix_world=M@E
        # anneau lumineux + pupille
        bpy.ops.mesh.primitive_torus_add(major_radius=.0071,minor_radius=.00062,major_segments=96,minor_segments=12); o=bpy.context.object; o.data.materials.append(m['oeil']); o.matrix_world=M@E@Matrix.Translation((0,0,.0040))
        o=sphere((0,0,0),.0066,m['verre'],seg=48); o.matrix_world=M@E@Matrix.Translation((0,0,.0012))@Matrix.Diagonal((1,1,.55,1))
        o=sphere((0,0,0),.0020,m['oeil'],seg=32); o.matrix_world=M@E@Matrix.Translation((0,0,.0046))
        # paupieres : deux coques qui glissent
        for up,op in((1,eye_open),(-1,.95)):
            def lid(a,b_,c2,up=up,op=op):
                r=np.sqrt(a*a+b_*b_+(c2+.004)**2); q=np.abs(r-.0222)-.0007
                return smax(np.maximum(q,-(c2-.002)),-(up*b_-(op*.0185-.0085+.10*a*s*up)),.0008)
            Z0=M@E; # axes : X local, Y local ~ haut
            sdf_mesh(lid,(-.026,-.026,-.004),(.026,.026,.024),.0006,m['ti'] if up>0 else m['acier'],'paupiere',Z0)
    # --- moyeu d oreille : roulement, turbine, bagues
    for s in(-1,1):
        h=surf(HUB[0],HUB[1],-.010,s); fd=V((s,.03,0)).normalized(); E=frame(h,h+fd); P=lambda q:T(h+fd*q)
        ring=lambda r0,r1,z0,z1,mm,sg=128: lathe([(0,r0),(.15,r0+.0004),(.85,r0+.0004),(1,r0-.0006),(1,r1+.0006),(.85,r1),(.0,r1)],P(z0),P(z1),m[mm],sg,ferme=r1>.001)
        ring(.0360,.0318,.004,.0175,'poli'); ring(.0305,.0270,.000,.0150,'gun'); ring(.0258,.0236,.002,.0185,'ti'); ring(.0150,.0112,.004,.0215,'poli'); ring(.0100,.0,.004,.0195,'gun'); ring(.0058,.0,.015,.0235,'ti',6)
        it=[]
        for q in range(26):
            it.append((M@E@Matrix.Rotation(q/26*2*math.pi,4,'Z')@Matrix.Translation((.0192,0,.0105))@Matrix.Rotation(.62,4,'X')@Matrix.Diagonal((.0046,.0005,.0048,1)),lambda bm,X:bmesh.ops.create_cube(bm,size=2,matrix=X)))
        merge_small(it,m['ti'],'turbine')
        it=[(M@E@Matrix.Rotation(q/48*2*math.pi,4,'Z')@Matrix.Translation((.0287,0,.0152))@Matrix.Diagonal((.0012,.0004,.0008,1)),lambda bm,X:bmesh.ops.create_cube(bm,size=2,matrix=X)) for q in range(48)]
        merge_small(it,m['poli'],'graduations')
        bpy.ops.mesh.primitive_torus_add(major_radius=.0247,minor_radius=.0006,major_segments=96,minor_segments=8); o=bpy.context.object; o.data.materials.append(m['lumd']); o.matrix_world=M@E@Matrix.Translation((0,0,.0150))
        for (uu,vv,rr) in((.199,-.060,.0135),(.170,-.073,.0090),(.226,-.083,.0085)):
            a=surf(uu,vv,-.006,s); b2=surf(uu,vv,.004,s); n_=(b2-a).normalized(); Q=lambda q:T(a+n_*q)
            lathe([(0,rr*.97),(.15,rr),(.85,rr),(1,rr*.95),(1,rr*.74),(0,rr*.74)],Q(.0),Q(.0115),m['poli'],72,ferme=True); lathe([(0,rr*.66),(.9,rr*.66),(1,rr*.6),(1,rr*.4),(0,rr*.4)],Q(.0),Q(.0100),m['gun'],64,ferme=True); lathe([(0,rr*.30),(.85,rr*.30),(1,rr*.22)],Q(.0),Q(.0125),m['ti'],6)
            F_=frame(a,a+n_); merge_small([(M@F_@Matrix.Rotation(q/14*2*math.pi,4,'Z')@Matrix.Translation((rr*.70,0,.0085))@Matrix.Diagonal((rr*.07,.0005,.0024,1)),lambda bm,X:bmesh.ops.create_cube(bm,size=2,matrix=X)) for q in range(14)],m['ti'])
        # --- verins de joue : du moyeu a la lamelle de bouche, et de la pommette a la machoire
        def verin(a,b,r,k=.55):
            a=T(a);b=T(b);v=b-a; rod(a,a+v*k,r,m['gun'],.15,24); lathe([(0,r*1.18),(1,r*1.18)],a+v*(k-.10),a+v*k,m['poli'],24); lathe([(0,r*1.12),(1,r*1.12)],a+v*.06,a+v*.12,m['ti'],24); rod(a+v*k,b,r*.55,m['poli'],.1,20); sphere(b,r*.95,m['ti'],seg=20); sphere(a,r*1.15,m['ti'],seg=20)
        verin(surf(.128,-.034,-.0005,s),surf(.052,-.0605,-.0010,s),.0026)
        verin(surf(.126,-.0415,-.0005,s),surf(.066,-.0590,-.0015,s),.0019,.45)
        verin(surf(.119,-.064,-.0030,s),surf(.070,-.094,-.0030,s),.0023)
        verin(surf(.116,-.0705,-.0030,s),surf(.071,-.1005,-.0035,s),.0017,.4)
        # tempe : petits actionneurs sous l arcade
        for q in range(4): a=surf(.094+.0095*q,.0285-.001*q,-.004,s); b2=surf(.094+.0095*q,.0285-.001*q,.0022,s); lathe([(0,.0034),(.7,.0034),(.75,.0026),(1,.0026)],T(a),T(b2),m['poli' if q%2 else 'gun'],24)
        # vis affleurantes
        for (uu,vv) in((.095,.0745),(.018,.1075),(.108,.014),(.036,-.054),(.130,-.054),(.066,-.1400),(.0345,-.0660)):
            a=surf(uu,vv,-.001,s); b2=surf(uu,vv,.0030,s); n_=(b2-a).normalized(); off=.0030 if uu<.12 else .0022
            p=surf(uu,vv,off,s); lathe([(0,.0021),(.8,.0021),(1,.0017),(1,.0011),(.55,.0010),(.55,0.0001)],T(p-n_*.0015),T(p+n_*.0007),m['poli'],20)
        # cables fins derriere la machoire
        for q in range(4): tube([T(surf(.170+.012*q,-.050,-.006,s)),T(surf(.175+.012*q,-.075,.004,s)),T(V((s*(.052-.008*q),.045+.008*q,-.125))),T(V((s*(.046-.008*q),.050+.008*q,-.18)))],.0034-.0004*(q%2),m['cable'] if q%2==0 else m['poli'],res=12)
# ---------------------------------------------------------------- sa largeur (17 decembre : Hedi la trouvait trop fine)
LARGE=1.18; ELARGIR=Matrix.Diagonal((LARGE,1,1,1))
_fine=tete
def tete(m,H,*a,**k):
    """la tete, elargie d une oreille a l autre. Les formes elles-memes sont elargies : une place penchee et elargie a la fois serait deformee par Blender"""
    av=set(bpy.data.objects); r=_fine(m,H,*a,**k); bpy.context.view_layer.update(); A=H@ELARGIR@H.inverted()
    for o in [o for o in bpy.data.objects if o not in av]: W=o.matrix_world.copy(); o.data=o.data.copy(); o.data.transform(W.inverted()@A@W)
    return r
