"""Bounded look-development on the existing packed episode, not a full rerender."""
import bpy, math, random, pathlib, json
from mathutils import Vector, Matrix
from bpy_extras.object_utils import world_to_camera_view
p=pathlib.Path.cwd()
s=bpy.context.scene
rig=bpy.data.objects.get('DuckRig')
assert rig and s.camera
duck=[o for o in rig.children if o.type=='MESH']
assert duck
s.frame_set(56)
bpy.context.view_layer.update()
cam=s.camera
focus=rig.location.copy()+Vector((0,0,.18));focus.z=.18
front=(cam.location-focus);front.z=0;front.normalize()
side=Vector((-front.y,front.x,0))
cam.animation_data_clear();cam.data.animation_data_clear()
cam.location=focus+front*1.05+Vector((0,0,.23))
def aim(obj,pt):obj.rotation_euler=(pt-obj.location).to_track_quat('-Z','Y').to_euler()
aim(cam,focus+Vector((0,0,.025)))
cam.data.lens=48
cam.data.dof.use_dof=True
cam.data.dof.aperture_fstop=4
cam.data.dof.focus_distance=(cam.location-focus).length
# Fit all evaluated duck vertices with safety margins.
ev=duck[0].evaluated_get(bpy.context.evaluated_depsgraph_get())
mesh=ev.to_mesh();points=[ev.matrix_world@v.co for v in mesh.vertices];ev.to_mesh_clear()
for attempt in range(12):
    bpy.context.view_layer.update()
    uv=[world_to_camera_view(s,cam,q) for q in points]
    box=[min(v.x for v in uv),max(v.x for v in uv),min(v.y for v in uv),max(v.y for v in uv)]
    if box[0]>.1 and box[1]<.9 and box[2]>.1 and box[3]<.86:break
    cam.location=focus+(cam.location-focus)*1.10;aim(cam,focus+Vector((0,0,.025)))
assert box[0]>.04 and box[1]<.96 and box[2]>.04 and box[3]<.96,box
cam.data.dof.focus_distance=(cam.location-focus).length
# Use textured external plants and trees with deterministic placement.
manifest=json.loads((p/'output/forest_assets.json').read_text())
rng=random.Random(42)
counts={}
for asset in manifest['assets']:
    before=set(s.objects)
    bpy.ops.import_scene.gltf(filepath=str(p/asset['gltf']))
    imported=[o for o in s.objects if o not in before]
    models=[o for o in imported if o.type=='MESH'];assert models,asset['asset']
    bpy.context.view_layer.update()
    matrices=[o.matrix_world.copy() for o in models]
    pts=[o.matrix_world@Vector(c) for o in models for c in o.bound_box]
    low=Vector(tuple(min(v[i] for v in pts) for i in range(3)))
    high=Vector(tuple(max(v[i] for v in pts) for i in range(3)))
    center=Vector(((low.x+high.x)/2,(low.y+high.y)/2,low.z))
    h=high.z-low.z;assert h>.0001
    if asset['asset']=='fir_tree_01':
        placements=[(-1.65,-.6,2.8),(-2.1,.75,3.6),(-3.2,-1.6,4.0),(-3.8,1.6,4.1),(-4.3,.15,3.8)]
    else:
        placements=[(-.55,-.53,.25),(-.5,.58,.35),(-.95,-.86,.45),(-1.2,.75,.4),(.38,-.65,.23),(.43,.67,.30),(-1.8,.1,.4)]
    for depth,lateral,height in placements:
        at=Vector((focus.x,focus.y,0))+front*depth+side*lateral
        tf=Matrix.Translation(at)@Matrix.Rotation(rng.random()*math.tau,4,'Z')@Matrix.Scale(height/h,4)@Matrix.Translation(-center)
        for o,m in zip(models,matrices):
            c=o.copy();c.parent=None;s.collection.objects.link(c);c.matrix_world=tf@m
    counts[asset['asset']]=len(models)*len(placements)
    for o in imported:bpy.data.objects.remove(o,do_unlink=True)
# A bounded bark-textured trunk proxy layer supplements scanned ferns.
# These trunks are procedurally modeled, NOT downloaded full-tree models.
bark=bpy.data.materials.new('Scanned bark on procedural trunks');bark.use_nodes=True
nodes=bark.node_tree.nodes;links=bark.node_tree.links;bs=nodes.get('Principled BSDF')
tex=nodes.new('ShaderNodeTexImage');tex.image=bpy.data.images.load(str(p/'assets/bark.jpg'))
co=nodes.new('ShaderNodeTexCoord');links.new(co.outputs['UV'],tex.inputs['Vector']);links.new(tex.outputs['Color'],bs.inputs['Base Color'])
bs.inputs['Roughness'].default_value=.88
bump=nodes.new('ShaderNodeBump');bump.inputs['Strength'].default_value=.65;bump.inputs['Distance'].default_value=.035
links.new(tex.outputs['Color'],bump.inputs['Height']);links.new(bump.outputs['Normal'],bs.inputs['Normal'])
for i,(d,x,h,r) in enumerate([(-1.5,-.55,3.4,.14),(-1.9,.72,3.8,.18),(-2.7,-1.25,4.1,.17),(-3.3,.35,4.3,.16),(-4.1,1.3,4.8,.20),(-4.5,-.5,4.7,.16),(-5.1,-1.8,5.1,.22),(-5.4,2.0,5.3,.19)]):
    pos=Vector((focus.x,focus.y,0))+front*d+side*x
    verts=[];faces=[];levels=8;segments=14
    for z in range(levels):
        t=z/(levels-1)
        for j in range(segments):
            a=math.tau*j/segments
            rad=r*(1-.55*t)*(1+.12*math.sin(a*5+i)+.06*math.cos(a*3+z*.5))
            verts.append((pos.x+rad*math.cos(a)+.09*t*t*math.sin(i),pos.y+rad*math.sin(a)+.07*t*t*math.cos(i),t*h))
    for z in range(levels-1):
        for j in range(segments):faces.append((z*segments+j,z*segments+(j+1)%segments,(z+1)*segments+(j+1)%segments,(z+1)*segments+j))
    me=bpy.data.meshes.new(f'Trunk_{i:02}');me.from_pydata(verts,[],faces);me.update()
    ob=bpy.data.objects.new(me.name,me);s.collection.objects.link(ob);ob.data.materials.append(bark)
    uv=me.uv_layers.new(name='Bark UV')
    for poly in me.polygons:
        poly.use_smooth=True
        for k,li in enumerate(poly.loop_indices):
            q=me.loops[li].vertex_index;zz,jj=divmod(q,segments)
            u=jj/segments
            if poly.index%segments==segments-1 and jj==0:u=1
            uv.data[li].uv=(u*1.8,zz/(levels-1)*h*1.5)
counts['procedural_bark_trunks']=8
# Add soft, warm sunlight against a cooler environment.
bpy.ops.object.light_add(type='SUN',location=focus+Vector((1,-1,2)))
sun=bpy.context.object;sun.name='Warm canopy sunlight';sun.data.energy=1.65;sun.data.color=(1,.83,.62);sun.data.angle=.14;aim(sun,focus)
if s.world and s.world.use_nodes:
    for n in s.world.node_tree.nodes:
        if n.type=='BACKGROUND':n.inputs['Strength'].default_value=.55
s.view_settings.view_transform='AgX'
s.render.engine='CYCLES';s.cycles.device='CPU';s.cycles.samples=64;s.cycles.use_adaptive_sampling=True;s.cycles.adaptive_threshold=.025
s.cycles.use_denoising=True;s.cycles.denoiser='OPENIMAGEDENOISE'
for layer in s.view_layers:layer.cycles.use_denoising=True
s.render.resolution_x=540;s.render.resolution_y=960;s.render.resolution_percentage=100
s.render.image_settings.file_format='PNG'
s.render.filepath=str(p/'output/forest_hero.png')
bpy.ops.render.render(write_still=True)
# Controlled second image without denoising for comparison, same composition.
s.cycles.use_denoising=False
for layer in s.view_layers:layer.cycles.use_denoising=False
s.render.filepath=str(p/'output/forest_raw.png')
bpy.ops.render.render(write_still=True)
s.cycles.use_denoising=True
for layer in s.view_layers:layer.cycles.use_denoising=True
bpy.ops.file.pack_all();bpy.ops.wm.save_as_mainfile(filepath=str(p/'output/forest_lookdev.blend'))
(p/'output/forest_audit.json').write_text(json.dumps(dict(blender=bpy.app.version_string,frame=56,resolution=[540,960],samples=64,asset_instances=counts,camera_bounds=box,denoising='OpenImageDenoise',scope='two stills, not animation'),indent=2))
