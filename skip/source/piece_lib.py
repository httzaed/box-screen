import re
src=open('piece.py').read().replace("D=1.4 ","D=1.2 "); exec(src)
YAWS=[math.radians(-75+7.5*i) for i in range(14)]     # angles de la tete dans la piece (0 = face a nous, - = vers la gauche)
PITCH=[.02,.15,.28,.41]
def monter(m):
    """corps sans tete, tete posee a part (une seule fois), cou refait a chaque pose"""
    P=pose_piece(0); vraie=corps.tete; corps.tete=lambda *a,**k:None; vcou=corps.cou; corps.cou=lambda *a,**k:None   # le cou vient avec la tete : sinon il y en a deux
    cp=ajoute(lambda:skip(m,P,.0013,.0034,.0028)); corps.tete=vraie; corps.cou=vcou
    M0=Matrix.Scale(1.27,4); av=set(bpy.data.objects); tete(m,M0,.0013,eye_open=.66); tt=[o for o in bpy.data.objects if o not in av]; bpy.context.view_layer.update()
    base={o.name:(M0.inverted()@o.matrix_world) for o in tt}; return P,cp,tt,base
def poser_tete(m,P,tt,base,tot,pitch):
    for o in list(bpy.data.objects):
        if o.get('cou'): bpy.data.objects.remove(o)
    P['tete']=Matrix.Translation((0,-.052-.03*pitch,2.690-.02*pitch))@Matrix.Rotation(tot-FACE,4,'Z')@Matrix.Rotation(pitch,4,'X')@Matrix.Scale(1.27,4)
    for o in tt: o.matrix_world=G@P['tete']@base[o.name]
    vr=globals()['tete']; globals()['tete']=lambda *a,**k:None
    try: c=ajoute(lambda:cou_tete(m,P,.0013))
    finally: globals()['tete']=vr
    for o in c: o['cou']=1
    return c
