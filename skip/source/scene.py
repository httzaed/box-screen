from lib import *
def softbox(loc,target,size,power,col=(1,1,1),shape='RECTANGLE'):
    l=bpy.data.lights.new('l','AREA'); l.shape=shape; l.size=size[0]; l.size_y=size[1]; l.energy=power; l.color=col
    o=bpy.data.objects.new('l',l); bpy.context.scene.collection.objects.link(o); o.matrix_world=frame(loc,target)@Matrix.Rotation(math.pi,4,'X'); return o
def camera(loc,target,lens=70,fstop=None,focus=None,roll=0):
    c=bpy.data.cameras.new('cam'); c.lens=lens; o=bpy.data.objects.new('cam',c); bpy.context.scene.collection.objects.link(o)
    o.matrix_world=frame(loc,target)@Matrix.Rotation(math.pi,4,'X')
    d=(V(target)-V(loc)).normalized(); r=d.cross(V((0,0,1))).normalized(); u=r.cross(d); o.matrix_world=Matrix((r,u,-d)).transposed().to_4x4(); o.matrix_world.translation=V(loc)
    M=Matrix((r,u,-d)).transposed().to_4x4(); M.translation=V(loc); o.matrix_world=M
    if fstop: c.dof.use_dof=True; c.dof.aperture_fstop=fstop; c.dof.focus_distance=(V(focus or target)-V(loc)).length
    bpy.context.scene.camera=o; return o
def world(top=(.075,.085,.105),bot=(.006,.006,.008),k=1):
    w=bpy.data.worlds.new('w'); bpy.context.scene.world=w; w.use_nodes=True; t=w.node_tree; t.nodes.clear()
    o=t.nodes.new('ShaderNodeOutputWorld'); b=t.nodes.new('ShaderNodeBackground'); g=t.nodes.new('ShaderNodeTexGradient'); c=t.nodes.new('ShaderNodeTexCoord'); m=t.nodes.new('ShaderNodeMapping'); r=t.nodes.new('ShaderNodeValToRGB')
    m.inputs['Rotation'].default_value=(0,math.pi/2,0); t.links.new(c.outputs['Generated'],m.inputs[0]); t.links.new(m.outputs[0],g.inputs[0]); t.links.new(g.outputs[0],r.inputs[0])
    r.color_ramp.elements[0].color=(*bot,1); r.color_ramp.elements[1].color=(*top,1); t.links.new(r.outputs[0],b.inputs[0]); b.inputs[1].default_value=k; t.links.new(b.outputs[0],o.inputs[0])
_carte=None
def carte(s):
    """la carte graphique (OptiX) si elle est la, sinon le processeur"""
    global _carte
    if _carte is None:
        _carte=False
        try:
            p=bpy.context.preferences.addons['cycles'].preferences; p.compute_device_type='OPTIX'; p.get_devices()
            for d in p.devices: d.use=d.type=='OPTIX'; _carte=_carte or d.use
        except Exception: pass
        print('rendu sur', 'la carte graphique' if _carte else 'le processeur',flush=True)
    return 'GPU' if _carte else 'CPU'
def render(path,w,h,spp=64,exposure=0,denoise=True):
    s=bpy.context.scene; s.render.engine='CYCLES'; c=s.cycles; c.device=carte(s); c.samples=spp; c.use_adaptive_sampling=True; c.adaptive_threshold=.02
    c.max_bounces=6; c.diffuse_bounces=2; c.glossy_bounces=5; c.transmission_bounces=4; c.caustics_reflective=False; c.caustics_refractive=False; c.sample_clamp_indirect=4; c.sample_clamp_direct=0
    c.use_denoising=denoise
    if denoise: c.denoiser='OPENIMAGEDENOISE'; c.denoising_input_passes='RGB_ALBEDO_NORMAL'; c.denoising_use_gpu=c.device=='GPU'
    s.render.resolution_x=w; s.render.resolution_y=h; s.render.resolution_percentage=100; s.render.use_persistent_data=True
    s.view_settings.view_transform='Raw' if False else 'Standard'; s.view_settings.exposure=exposure
    s.render.image_settings.file_format='OPEN_EXR'; s.render.image_settings.color_depth='16'; s.render.filepath=path; s.render.threads_mode='AUTO'
    bpy.ops.render.render(write_still=True)
