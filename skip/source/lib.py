import bpy, bmesh, math, random
import numpy as np
from mathutils import Vector, Matrix, Quaternion
from skimage.measure import marching_cubes
V=Vector

# ---------- remise a zero
def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)

def link(o,mat=None,parent=None):
    bpy.context.scene.collection.objects.link(o)
    if mat is not None: o.data.materials.clear(); o.data.materials.append(mat)
    return o

# ---------- SDF (numpy)
def smin(a,b,k):
    h=np.clip(.5+.5*(b-a)/k,0,1); return b+(a-b)*h-k*h*(1-h)
def smax(a,b,k): return -smin(-a,-b,k)
def sub(a,b,k=.004): return smax(a,-b,k)
def ell(x,y,z,c,r):
    px,py,pz=(x-c[0]),(y-c[1]),(z-c[2])
    k0=np.sqrt((px/r[0])**2+(py/r[1])**2+(pz/r[2])**2)+1e-9
    k1=np.sqrt((px/r[0]**2)**2+(py/r[1]**2)**2+(pz/r[2]**2)**2)+1e-9
    return k0*(k0-1)/k1
def rbox(x,y,z,c,h,r):
    qx,qy,qz=np.abs(x-c[0])-h[0]+r,np.abs(y-c[1])-h[1]+r,np.abs(z-c[2])-h[2]+r
    return np.sqrt(np.maximum(qx,0)**2+np.maximum(qy,0)**2+np.maximum(qz,0)**2)+np.minimum(np.maximum(qx,np.maximum(qy,qz)),0)-r
def cap(x,y,z,a,b,ra,rb=None):
    rb=ra if rb is None else rb
    a=np.array(a,float);b=np.array(b,float);ba=b-a
    t=np.clip(((x-a[0])*ba[0]+(y-a[1])*ba[1]+(z-a[2])*ba[2])/ba.dot(ba),0,1)
    return np.sqrt((x-a[0]-ba[0]*t)**2+(y-a[1]-ba[1]*t)**2+(z-a[2]-ba[2]*t)**2)-(ra+(rb-ra)*t)
def sdf_mesh(f,lo,hi,res,mat,name='sdf',M=None,smooth=2):
    n=[int((hi[i]-lo[i])/res)+1 for i in range(3)]
    ax=[np.linspace(lo[i],lo[i]+res*(n[i]-1),n[i],dtype=np.float32) for i in range(3)]
    x=ax[0][:,None,None];y=ax[1][None,:,None];z=ax[2][None,None,:]
    d=np.broadcast_to(f(x,y,z),n).astype(np.float32).copy()
    d[0]=d[-1]=1;d[:,0]=d[:,-1]=1;d[:,:,0]=d[:,:,-1]=1
    v,t,_,_=marching_cubes(d,0.0,spacing=(res,)*3)
    v=v+np.array(lo)
    # lissage taubin leger
    if smooth:
        from scipy.sparse import coo_matrix,diags
        e=np.concatenate([t[:,[0,1]],t[:,[1,2]],t[:,[2,0]]])
        e=np.concatenate([e,e[:,::-1]])
        A=coo_matrix((np.ones(len(e)),(e[:,0],e[:,1])),shape=(len(v),)*2).tocsr();A.data[:]=1
        D=diags(1/np.maximum(A.sum(1).A1 if hasattr(A.sum(1),'A1') else np.asarray(A.sum(1)).ravel(),1));L=D@A
        for _ in range(smooth):
            v=v+.5*(L@v-v); v=v-.52*(L@v-v)
    me=bpy.data.meshes.new(name)
    me.from_pydata(v.tolist(),[],t[:,::-1].tolist()); me.update()
    me.polygons.foreach_set('use_smooth',np.ones(len(me.polygons),bool))
    o=bpy.data.objects.new(name,me); link(o,mat)
    if M is not None: o.matrix_world=M
    return o

# ---------- maillages simples
def finish(me,ang=35):
    me.polygons.foreach_set('use_smooth',np.ones(len(me.polygons),bool))
    me.set_sharp_from_angle(angle=math.radians(ang)); me.update()
def frame(p0,p1,up=(0,0,1)):
    """matrice : Z local va de p0 a p1"""
    p0=V(p0);p1=V(p1);z=(p1-p0).normalized();u=V(up)
    if abs(z.dot(u))>.98:u=V((0,1,0))
    x=u.cross(z).normalized();y=z.cross(x)
    M=Matrix((x,y,z)).transposed().to_4x4();M.translation=p0
    return M
def lathe(prof,p0,p1,mat,seg=48,name='lathe',ferme=False):
    """prof : liste (t de 0 a 1, rayon)"""
    L=(V(p1)-V(p0)).length; bm=bmesh.new(); rings=[]
    for t,r in prof:
        rings.append([bm.verts.new((r*math.cos(2*math.pi*i/seg),r*math.sin(2*math.pi*i/seg),t*L)) for i in range(seg)])
    for a,b in zip(rings,rings[1:]):
        for i in range(seg): bm.faces.new((a[i],a[(i+1)%seg],b[(i+1)%seg],b[i]))
    if ferme:
        a,b=rings[-1],rings[0]
        for i in range(seg): bm.faces.new((a[i],a[(i+1)%seg],b[(i+1)%seg],b[i]))
        bmesh.ops.recalc_face_normals(bm,faces=bm.faces[:])
    else: bm.faces.new(rings[0][::-1]); bm.faces.new(rings[-1])
    me=bpy.data.meshes.new(name); bm.to_mesh(me); bm.free(); finish(me)
    o=bpy.data.objects.new(name,me); link(o,mat); o.matrix_world=frame(p0,p1); return o
def rod(p0,p1,r,mat,ch=.2,seg=32):
    L=(V(p1)-V(p0)).length; c=min(r*ch,L*.2)/L
    return lathe([(0,r*(1-ch)),(c,r),(1-c,r),(1,r*(1-ch))],p0,p1,mat,seg)
def sphere(c,r,mat,scale=(1,1,1),seg=48):
    bm=bmesh.new(); bmesh.ops.create_uvsphere(bm,u_segments=seg,v_segments=seg//2,radius=r)
    me=bpy.data.meshes.new('s'); bm.to_mesh(me); bm.free(); finish(me,180)
    o=bpy.data.objects.new('s',me); link(o,mat); o.location=c; o.scale=scale; return o
def box(c,h,mat,rot=(0,0,0),bev=.008,seg=3,M=None):
    bm=bmesh.new(); bmesh.ops.create_cube(bm,size=2)
    for v in bm.verts: v.co=V((v.co.x*h[0],v.co.y*h[1],v.co.z*h[2]))
    bmesh.ops.bevel(bm,geom=bm.edges[:],offset=bev,segments=seg,profile=.5,affect='EDGES')
    me=bpy.data.meshes.new('b'); bm.to_mesh(me); bm.free(); finish(me,40)
    o=bpy.data.objects.new('b',me); link(o,mat)
    from mathutils import Euler
    o.matrix_world=(M or Matrix())@(Matrix.Translation(V(c))@Euler(rot).to_matrix().to_4x4()); return o
def tube(pts,r,mat,ext=0,cyclic=False,res=10,kind='NURBS',bevres=6,M=None):
    """pts : (x,y,z) ou (x,y,z,facteur)"""
    cu=bpy.data.curves.new('c','CURVE'); cu.dimensions='3D'; cu.twist_mode='Z_UP' if ext else 'MINIMUM'
    cu.bevel_depth=r; cu.bevel_resolution=bevres; cu.extrude=ext; cu.use_fill_caps=True; cu.resolution_u=res
    sp=cu.splines.new(kind); sp.points.add(len(pts)-1)
    for p,q in zip(sp.points,pts):
        p.co=(q[0],q[1],q[2],1); p.radius=q[3] if len(q)>3 else 1
    if kind=='NURBS': sp.order_u=4; sp.use_endpoint_u=not cyclic
    sp.use_cyclic_u=cyclic; sp.use_smooth=True
    o=bpy.data.objects.new('c',cu); link(o,mat)
    if M is not None:o.matrix_world=M
    return o
def merge_small(items,mat,name='petits'):
    """items : liste de (matrice, bmesh-maker) fusionnes"""
    bm=bmesh.new()
    for M,mk in items: mk(bm,M)
    me=bpy.data.meshes.new(name); bm.to_mesh(me); bm.free(); finish(me,40)
    o=bpy.data.objects.new(name,me); link(o,mat); return o
def mk_sphere(r,seg=12): return lambda bm,M: bmesh.ops.create_uvsphere(bm,u_segments=seg,v_segments=seg//2+1,radius=r,matrix=M)
def mk_cyl(r,h,seg=16,r2=None): return lambda bm,M: bmesh.ops.create_cone(bm,cap_ends=True,segments=seg,radius1=r,radius2=r if r2 is None else r2,depth=h,matrix=M)
def rivets(obj,rays,r,mat,flat=.45):
    """pose des rivets la ou les rayons (origine, direction, monde) touchent obj"""
    bpy.context.view_layer.update(); Mi=obj.matrix_world.inverted(); it=[]
    for o,d in rays:
        a=Mi@V(o); dd=(Mi.to_3x3()@V(d)).normalized()
        ok,loc,nor,_=obj.ray_cast(a,dd)
        if not ok: continue
        p=obj.matrix_world@loc; n=(obj.matrix_world.to_3x3()@nor).normalized()
        it.append((frame(p,p+n)@Matrix.Diagonal((1,1,flat,1)),mk_sphere(r,14)))
    if it: return merge_small(it,mat,'rivets')

# ---------- matieres
class N:
    def __init__(s,name):
        s.m=bpy.data.materials.new(name); s.m.use_nodes=True; s.t=s.m.node_tree; s.t.nodes.clear()
        s.out=s.t.nodes.new('ShaderNodeOutputMaterial')
    def n(s,typ,**k):
        o=s.t.nodes.new(typ)
        for a,b in k.items():
            if a.startswith('_'): setattr(o,a[1:],b)
        return o
    def l(s,a,b): s.t.links.new(a,b)
    def noise(s,co,scale,detail=4,rough=.55,dist=0):
        o=s.n('ShaderNodeTexNoise'); o.inputs['Scale'].default_value=scale;o.inputs['Detail'].default_value=detail;o.inputs['Roughness'].default_value=rough;o.inputs['Distortion'].default_value=dist
        s.l(co,o.inputs['Vector']); return o.outputs['Fac'] if 'Fac' in o.outputs else o.outputs[0]
    def ramp(s,f,stops):
        r=s.n('ShaderNodeValToRGB'); e=r.color_ramp.elements
        while len(e)<len(stops): e.new(.5)
        for el,(p,c) in zip(e,stops): el.position=p; el.color=(c if len(c)==4 else (*c,1)) if hasattr(c,'__len__') else (c,c,c,1)
        s.l(f,r.inputs[0]); return r.outputs[0]
    def mixc(s,f,a,b,mode='MIX'):
        m=s.n('ShaderNodeMix'); m.data_type='RGBA'; m.blend_type=mode
        for sock,val in ((m.inputs[0],f),(m.inputs[6],a),(m.inputs[7],b)):
            if hasattr(val,'is_output'): s.l(val,sock)
            else: sock.default_value=val if not hasattr(val,'__len__') else (*val,1)[:4]
        return m.outputs[2]
    def math(s,op,a,b=0,clamp=False):
        m=s.n('ShaderNodeMath'); m.operation=op; m.use_clamp=clamp
        for i,val in enumerate((a,b)):
            if hasattr(val,'is_output'): s.l(val,m.inputs[i])
            else: m.inputs[i].default_value=val
        return m.outputs[0]

def metal(name,dark,light,rough=(.22,.5),tint=0,scratch=.25,hammer=0,wear=.6,grime=.8,scale=1.,ao=True):
    s=N(name); co=s.n('ShaderNodeTexCoord').outputs['Object']; geo=s.n('ShaderNodeNewGeometry')
    big=s.noise(co,5*scale,5,.6); mid=s.noise(co,26*scale,6,.65,.4); fin=s.noise(co,160*scale,3,.6)
    f=s.math('ADD',s.math('MULTIPLY',big,.6),s.math('MULTIPLY',mid,.4))
    f2=s.ramp(f,[(.36,0.),(.64,1.)])
    col=s.mixc(f2,dark,light)
    if tint:   # acier chauffe : paille, violet, bleu
        t=s.noise(co,3.1*scale,2,.5,1.2)
        tc=s.ramp(t,[(.40,(.62,.60,.58)),(.50,(.62,.42,.20)),(.56,(.38,.16,.30)),(.62,(.10,.14,.42)),(.72,(.22,.34,.46))])
        tm=s.ramp(t,[(.42,0.),(.56,1.)])
        col=s.mixc(s.math('MULTIPLY',tm,tint),col,tc)
    # usure des aretes
    edge=s.ramp(geo.outputs['Pointiness'],[(.505,0.),(.56,1.)])
    em=s.math('MULTIPLY',s.math('MULTIPLY',edge,s.ramp(mid,[(.35,0.),(.6,1.)])),wear)
    col=s.mixc(em,col,(.72,.72,.74))
    ro=s.math('ADD',rough[0],s.math('MULTIPLY',s.ramp(mid,[(.3,0.),(.75,1.)]),rough[1]-rough[0]))
    ro=s.math('ADD',ro,s.math('MULTIPLY',s.math('SUBTRACT',fin,.5),.10))
    if ao and grime:
        a=s.n('ShaderNodeAmbientOcclusion'); a.samples=4; a.inputs['Distance'].default_value=.035
        g=s.ramp(a.outputs['AO'],[(.25,1.),(.8,0.)]); g=s.math('MULTIPLY',g,grime)
        col=s.mixc(g,col,(.018,.014,.012)); ro=s.math('ADD',ro,s.math('MULTIPLY',g,.35))
    # relief : rayures fines + martelage
    mp=s.n('ShaderNodeMapping'); mp.inputs['Scale'].default_value=(9,9,340); mp.inputs['Rotation'].default_value=(.5,.9,.2); s.l(co,mp.inputs[0])
    sc=s.noise(mp.outputs[0],1.6*scale,2,.5)
    sc=s.ramp(sc,[(.60,0.),(.70,1.)])
    h=s.math('ADD',s.math('MULTIPLY',sc,-.12*scratch),s.math('MULTIPLY',mid,.25))
    if hammer:
        vo=s.n('ShaderNodeTexVoronoi'); vo.feature='SMOOTH_F1'; vo.inputs['Scale'].default_value=34*scale; s.l(co,vo.inputs['Vector'])
        h=s.math('ADD',h,s.math('MULTIPLY',vo.outputs['Distance'],hammer))
    b=s.n('ShaderNodeBump'); b.inputs['Strength'].default_value=.35; b.inputs['Distance'].default_value=.004; s.l(h,b.inputs['Height'])
    p=s.n('ShaderNodeBsdfPrincipled'); p.inputs['Metallic'].default_value=1
    s.l(col,p.inputs['Base Color']); s.l(s.math('MAXIMUM',ro,.08),p.inputs['Roughness']); s.l(b.outputs[0],p.inputs['Normal'])
    s.l(p.outputs[0],s.out.inputs[0]); return s.m

def plain(name,col,rough=.5,metal=0,coat=0,bump=0,bscale=200,sheen=0,spec=.5):
    s=N(name); p=s.n('ShaderNodeBsdfPrincipled'); p.inputs['Base Color'].default_value=(*col,1); p.inputs['Roughness'].default_value=rough
    p.inputs['Metallic'].default_value=metal; p.inputs['Coat Weight'].default_value=coat; p.inputs['Coat Roughness'].default_value=.08
    p.inputs['Sheen Weight'].default_value=sheen; p.inputs['Specular IOR Level'].default_value=spec
    if bump:
        co=s.n('ShaderNodeTexCoord').outputs['Object']; n=s.noise(co,bscale,4,.6)
        b=s.n('ShaderNodeBump'); b.inputs['Strength'].default_value=bump; b.inputs['Distance'].default_value=.003; s.l(n,b.inputs['Height']); s.l(b.outputs[0],p.inputs['Normal'])
    s.l(p.outputs[0],s.out.inputs[0]); return s.m

def emit(name,col,strength):
    s=N(name); e=s.n('ShaderNodeEmission'); e.inputs[0].default_value=(*col,1); e.inputs[1].default_value=strength
    s.l(e.outputs[0],s.out.inputs[0]); return s.m

def lin(h):
    h=h.lstrip('#'); c=[int(h[i:i+2],16)/255 for i in (0,2,4)]
    return tuple(x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4 for x in c)
