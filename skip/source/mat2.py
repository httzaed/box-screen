from lib import *
PINK=lin('#ff3fae')
def alu(name,base,rough,var=.05,brush=.0,bdir=(1,1,60),gap=.75,coat=0,aniso=0,fine=.12):
    """metal usine, propre : leger brossage, joints sombres"""
    s=N(name); co=s.n('ShaderNodeTexCoord').outputs['Object']
    big=s.noise(co,9,3,.5); f=s.ramp(big,[(.35,0.),(.65,1.)])
    col=s.mixc(f,tuple(c*(1-var*1.4) for c in base),tuple(min(1,c*(1+var*1.4)) for c in base))
    ro=s.math('ADD',rough-var*.6,s.math('MULTIPLY',f,var*1.2))
    if gap:
        a=s.n('ShaderNodeAmbientOcclusion'); a.samples=4; a.inputs['Distance'].default_value=.010
        g=s.math('MULTIPLY',s.ramp(a.outputs['AO'],[(.30,1.),(.75,0.)]),gap); col=s.mixc(g,col,(.012,.013,.016))
    p=s.n('ShaderNodeBsdfPrincipled'); p.inputs['Metallic'].default_value=1; s.l(col,p.inputs['Base Color'])
    if brush:
        mp=s.n('ShaderNodeMapping'); mp.inputs['Scale'].default_value=tuple(b*14 for b in bdir); s.l(co,mp.inputs[0]); n=s.noise(mp.outputs[0],1.5,3,.6)
        ro=s.math('ADD',ro,s.math('MULTIPLY',s.math('SUBTRACT',n,.5),brush))
        b=s.n('ShaderNodeBump'); b.inputs['Strength'].default_value=.10*brush*5; b.inputs['Distance'].default_value=.0008; s.l(n,b.inputs['Height']); s.l(b.outputs[0],p.inputs['Normal'])
    s.l(s.math('MAXIMUM',ro,.04),p.inputs['Roughness']); p.inputs['Coat Weight'].default_value=coat; p.inputs['Coat Roughness'].default_value=.04
    s.l(p.outputs[0],s.out.inputs[0]); return s.m
def mats2(acc=PINK,k=1.0):
    m={}
    m['ti']=alu('titane',(.43,.445,.47),.31,.035,.10,(1,1,30))          # gris clair satine
    m['acier']=alu('acier',(.215,.225,.248),.27,.035,.10,(1,1,30))        # gris moyen
    m['gun']=alu('canon',(.075,.079,.090),.30,.05,.08,(30,1,1),gap=.6)  # gris sombre
    m['poli']=alu('poli',(.60,.61,.63),.13,.03,gap=.5)                  # poli miroir
    m['noir']=alu('noir',(.020,.021,.025),.36,.05,gap=.5)
    m['cable']=plain('cable',(.010,.010,.012),.42,bump=.35,bscale=420,coat=.2)
    m['verre']=plain('verre',(.004,.005,.007),.03,coat=1,spec=.9)
    m['lum']=emit('lum',acc,9*k); m['lumd']=emit('lumd',acc,3.0*k); m['blanc']=emit('blanc',(.84,.93,1),13)
    m['pupil']=emit('pupil',tuple(c*.6+.4 for c in acc),20*k)
    m['lame1']=alu('lame1',(.36,.372,.40),.27,.012,.08,(30,30,1)); m['lame2']=alu('lame2',(.17,.178,.20),.24,.012,.08,(30,30,1))
    m['oeil']=emit('oeil',tuple(c*.86+.14*w for c,w in zip(acc,(.9,.55,1.))),15*k)
    m['marque']=emit('marque',(.86,.94,1),6.0); m['acc']=acc
    return m
