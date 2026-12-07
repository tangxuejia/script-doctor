"""Repair missing foliage opacity in the verified packed forest scene."""
import bpy,pathlib,json,hashlib
from mathutils import Vector
p=pathlib.Path.cwd()
s=bpy.context.scene
alpha=bpy.data.images.load(str((p/'assets/moss_alpha.jpg').resolve()),check_existing=True)
alpha.colorspace_settings.name='Non-Color'
assert min(alpha.size)>64
# Use original UVs: the independent opacity map belongs to this exact asset.
fixed=[]
for mat in bpy.data.materials:
    if not mat.use_nodes:continue
    nodes=mat.node_tree.nodes;links=mat.node_tree.links
    sources=[n for n in nodes if n.type=='TEX_IMAGE' and n.image and 'moss_01_diff' in (n.image.name+' '+n.image.filepath).lower()]
    if not sources:continue
    bs=next((n for n in nodes if n.type=='BSDF_PRINCIPLED'),None)
    if bs is None:raise RuntimeError('Missing Principled shader: '+mat.name)
    source=sources[0]
    tex=nodes.new('ShaderNodeTexImage');tex.name='Moss original opacity';tex.image=alpha
    if source.inputs['Vector'].is_linked:
        links.new(source.inputs['Vector'].links[0].from_socket,tex.inputs['Vector'])
    else:
        uv=nodes.new('ShaderNodeTexCoord');links.new(uv.outputs['UV'],tex.inputs['Vector'])
    for link in list(bs.inputs['Alpha'].links):links.remove(link)
    links.new(tex.outputs['Color'],bs.inputs['Alpha'])
    mat.surface_render_method='DITHERED'
    fixed.append(mat.name)
assert fixed,'No moss materials found'
# Make sure every vegetation material that uses the moss diffuse is covered.
for mat in bpy.data.materials:
    if not mat.use_nodes:continue
    if any(n.type=='TEX_IMAGE' and n.image and 'moss_01_diff' in (n.image.name+' '+n.image.filepath).lower() for n in mat.node_tree.nodes):
        assert mat.name in fixed
s.render.engine='CYCLES';s.cycles.device='CPU';s.cycles.samples=64;s.cycles.use_denoising=True
for layer in s.view_layers:layer.cycles.use_denoising=True
s.render.resolution_x=540;s.render.resolution_y=960;s.render.resolution_percentage=100
s.render.image_settings.file_format='PNG'
s.frame_set(56)
s.render.filepath=str(p/'output/forest_alpha_fixed.png')
bpy.ops.render.render(write_still=True)
bpy.ops.file.pack_all()
bpy.ops.wm.save_as_mainfile(filepath=str(p/'output/forest_alpha_fixed.blend'))
(p/'output/alpha_audit.json').write_text(json.dumps(dict(fixed_materials=fixed,alpha_size=list(alpha.size),alpha_sha256=hashlib.sha256((p/'assets/moss_alpha.jpg').read_bytes()).hexdigest(),frame=56,scope='one still; subjective quality pending'),indent=2))
