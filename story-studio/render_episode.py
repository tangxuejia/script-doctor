import bpy, math, pathlib, json, random, sys, os
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent))
from episode_plan import load
from mathutils import Vector, Matrix, Quaternion
from bpy_extras.object_utils import world_to_camera_view
p=pathlib.Path.cwd()
plan, production=load(os.environ.get('STORY_PLAN','story-studio/episode.json'))
N=production['frames']; fps=production['fps']
shots=production['timeline']
frame_specs=[(shot, f) for shot in shots for f in range(shot['start'],shot['end']+1)]
assert len(frame_specs)==N
start=int(os.environ.get('STORY_FRAME_START','1')); end=int(os.environ.get('STORY_FRAME_END',str(N)))
assert 1<=start<=end<=N and end-start+1<=120, 'Render chunks limited to 120 frames'
(p/'output/frames').mkdir(parents=True,exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
s=bpy.context.scene
bpy.ops.import_scene.gltf(filepath=str(p/'assets/duck.glb'))
meshes=[o for o in s.objects if o.type=='MESH']
assert len(meshes)==1
o=meshes[0]; bpy.context.view_layer.update()
coords=[o.matrix_world @ v.co for v in o.data.vertices]
lo=Vector(tuple(min(v[i] for v in coords) for i in range(3)))
hi=Vector(tuple(max(v[i] for v in coords) for i in range(3)))
base=Vector(((lo.x+hi.x)/2,(lo.y+hi.y)/2,lo.z)); sc=.42/max(hi-lo)
o.parent=None;o.matrix_world=Matrix.Identity(4)
o.data=o.data.copy()
for vert,v in zip(o.data.vertices,coords):vert.co=(v-base)*sc
for face in o.data.polygons: face.use_smooth=True
h=max(v.co.z for v in o.data.vertices)
verts=[v.co.copy() for v in o.data.vertices]
def avg(vs):return sum(vs,Vector((0,0,0)))/len(vs)
head=avg([v for v in verts if v.z>h*.79])
body=avg([v for v in verts if h*.36<v.z<h*.57])
forward=Vector((head.x-body.x,head.y-body.y,0))
assert forward.length>.01
forward.normalize()
side=Vector((-forward.y,forward.x,0))
neck=Vector((head.x,head.y,h*.59))
arm=bpy.data.armatures.new('DuckSkeleton');rig=bpy.data.objects.new('DuckRig',arm);s.collection.objects.link(rig)
bpy.context.view_layer.objects.active=rig;rig.select_set(True)
bpy.ops.object.mode_set(mode='EDIT')
def bone(name,a,b,parent=None):
    q=arm.edit_bones.new(name);q.head=a;q.tail=b
    if parent:q.parent=arm.edit_bones[parent]
    return q
bone('Body',body,body+Vector((0,0,h*.22)))
bone('Head',neck,Vector((head.x,head.y,h*.98)),'Body')
for sign,name in [(1,'Foot.L'),(-1,'Foot.R')]:
    subset=[v for v in verts if v.z<h*.24 and (v-body).dot(side)*sign>0]
    assert subset,name
    c=avg(subset)
    bone(name,Vector((c.x,c.y,h*.32)),Vector((c.x,c.y,h*.035)),'Body')
bpy.ops.object.mode_set(mode='OBJECT')
def smooth(a,b,x):
    t=max(0,min(1,(x-a)/(b-a)));return t*t*(3-2*t)
groups={n:o.vertex_groups.new(name=n) for n in ('Body','Head','Foot.L','Foot.R')}
counts={n:0 for n in groups}
for v in o.data.vertices:
    z=v.co.z/h; hw=smooth(.58,.78,z);fw=1-smooth(.16,.33,z)
    left=smooth(-.025,.025,(v.co-body).dot(side))
    weights={'Body':1-hw-fw,'Head':hw,'Foot.L':fw*left,'Foot.R':fw*(1-left)}
    assert abs(sum(weights.values())-1)<1e-6
    for n,w in weights.items():
        if w>1e-6:groups[n].add([v.index],w,'REPLACE');counts[n]+=1
assert min(counts.values())>0
mod=o.modifiers.new('Duck deformation','ARMATURE');mod.object=rig
o.parent=rig
for b in rig.pose.bones:b.rotation_mode='QUATERNION'
def rotate(name,world_axis,angle,frame):
    b=rig.pose.bones[name]
    axis=b.bone.matrix_local.to_3x3().inverted() @ world_axis
    b.rotation_quaternion=Quaternion(axis.normalized(),angle)
    b.keyframe_insert(data_path='rotation_quaternion',frame=frame)
s.render.fps=fps;s.frame_start=1;s.frame_end=N
# The director supplies explicit supported actions and shot timing.
distance=0.0
for shot,f in frame_specs:
    t=(f-shot['start'])/max(1,shot['end']-shot['start'])
    a=shot['action']
    walk=smooth(0,.15,t)*(1-smooth(.85,1,t)) if a=='walk' else 0
    phase=(f-shot['start'])/fps*math.tau*1.65
    look=.30*math.sin(math.pi*t) if a=='look' else 0
    rotate('Head',Vector((0,0,1)),look-.10*walk*math.sin(phase),f)
    rotate('Body',side,.045*walk*math.sin(phase*2),f)
    rotate('Foot.L',side,.29*walk*math.sin(phase),f)
    rotate('Foot.R',side,-.29*walk*math.sin(phase),f)
    distance+=.075/fps*walk
    rig.location=forward*distance
    rig.location.z=.010*walk*abs(math.sin(phase))
    rig.keyframe_insert(data_path='location',frame=f)
def evaluated(frame):
    s.frame_set(frame);bpy.context.view_layer.update()
    ev=o.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me=ev.to_mesh();v=[ev.matrix_world @ q.co for q in me.vertices];ev.to_mesh_clear();return v
# Avoid ground penetration; record evaluated deformation independently of root translation.
for f in range(1,N+1):
    v=evaluated(f);minimum=min(q.z for q in v)
    if minimum<.001:
        rig.location.z+=.001-minimum
        rig.keyframe_insert(data_path='location',frame=f)
delta=0.0
for shot in shots:
    if shot['action']=='idle':continue
    v1=evaluated(shot['start']);r1=rig.location.copy()
    for part in (.3,.5,.7):
        f=round(shot['start']+(shot['end']-shot['start'])*part)
        v2=evaluated(f);r2=rig.location.copy()
        delta=max(delta,max(((a-r1)-(b-r2)).length for a,b in zip(v1,v2)))
if any(s['action']!='idle' for s in shots):assert delta>.002,'No nonrigid deformation'
s.frame_set(1)
bpy.ops.mesh.primitive_plane_add(size=200,location=(0,0,0));g=bpy.context.object
mat=bpy.data.materials.new('Scanned forest ground');mat.use_nodes=True
n=mat.node_tree.nodes;l=mat.node_tree.links
tex=n.new('ShaderNodeTexImage');tex.image=bpy.data.images.load(str(p/'assets/ground.jpg'))
co=n.new('ShaderNodeTexCoord');mapping=n.new('ShaderNodeVectorMath');mapping.operation='SCALE';mapping.inputs[3].default_value=2.6
l.new(co.outputs['Object'],mapping.inputs[0]);l.new(mapping.outputs[0],tex.inputs['Vector'])
dark=n.new('ShaderNodeMixRGB');dark.blend_type='MULTIPLY';dark.inputs[0].default_value=1;dark.inputs[2].default_value=(.46,.58,.37,1)
l.new(tex.outputs['Color'],dark.inputs[1])
bs=n.get('Principled BSDF');l.new(dark.outputs[0],bs.inputs['Base Color']);bs.inputs['Roughness'].default_value=.93
bump=n.new('ShaderNodeBump');bump.inputs['Strength'].default_value=.32;bump.inputs['Distance'].default_value=.006
l.new(tex.outputs['Color'],bump.inputs['Height']);l.new(bump.outputs['Normal'],bs.inputs['Normal']);g.data.materials.append(mat)
# Imported scan geometry, not placeholder shapes. Keep it behind the performer.
scene_report=json.loads((p/'output/scene_assets.json').read_text())
for asset in scene_report['assets']:
    before=set(s.objects)
    bpy.ops.import_scene.gltf(filepath=str(p/asset['gltf']))
    imported=[obj for obj in s.objects if obj not in before]
    models=[obj for obj in imported if obj.type=='MESH']
    assert models,asset['asset']
    bpy.context.view_layer.update()
    mats=[obj.matrix_world.copy() for obj in models]
    pts=[obj.matrix_world @ Vector(c) for obj in models for c in obj.bound_box]
    low=Vector(tuple(min(v[i] for v in pts) for i in range(3)))
    high=Vector(tuple(max(v[i] for v in pts) for i in range(3)))
    center=Vector(((low.x+high.x)/2,(low.y+high.y)/2,low.z))
    span=max(high-low);assert span>0
    placements=[(-.65,-.75,.65),(-.8,.20,.5),(.15,-1.0,.8)] if 'rock' in asset['asset'] else [(-.5,-.55,.35),(-.4,.50,.3),(.45,-.7,.4),(-1,-.1,.5)]
    for k,(a,b,width) in enumerate(placements):
        offset=forward*a+side*b
        transform=Matrix.Translation(offset) @ Matrix.Rotation(k*.9,4,'Z') @ Matrix.Scale(width/span,4) @ Matrix.Translation(-center)
        for obj,m in zip(models,mats):
            copy=obj.copy();copy.parent=None;s.collection.objects.link(copy)
            copy.matrix_world=transform @ m
    for obj in imported:bpy.data.objects.remove(obj,do_unlink=True)
bpy.context.view_layer.update()
world=bpy.data.worlds.new('Forest');world.use_nodes=True;s.world=world
n=world.node_tree.nodes;env=n.new('ShaderNodeTexEnvironment');env.image=bpy.data.images.load(str(p/'assets/forest.hdr'));world.node_tree.links.new(env.outputs['Color'],n['Background'].inputs['Color']);n['Background'].inputs['Strength'].default_value=.55
def aim(obj,t):obj.rotation_euler=(Vector(t)-obj.location).to_track_quat('-Z','Y').to_euler()
for loc,power,color,size in [((-.6,-.7,1.05),24,(1,.83,.65),.65),((.45,.55,.8),15,(.82,.92,1),.5)]:
    bpy.ops.object.light_add(type='AREA',location=loc);q=bpy.context.object;q.data.energy=power;q.data.color=color;q.data.shape='DISK';q.data.size=size;aim(q,(0,0,h*.5))
bpy.ops.object.camera_add();cam=bpy.context.object;s.camera=cam;cam.data.lens=49
cam.data.dof.use_dof=True;cam.data.dof.aperture_fstop=5.6
s.render.resolution_x,s.render.resolution_y=production['resolution'];s.render.resolution_percentage=100
# Dolly tracks the duck while keeping feet and head inside frame.
bounds=[]
for shot,f in frame_specs:
    v=evaluated(f);focus=rig.location.copy()+Vector((0,0,h*.49));focus.z=h*.49
    t=(f-shot['start'])/max(1,shot['end']-shot['start'])
    zoom={'wide':1.28,'medium':1.10,'close':.92}[shot['camera']]
    offset=(forward*(.70-.05*t)+side*(.85+.08*t)+Vector((0,0,.48)))*zoom
    # Fit the evaluated character, rather than trusting a fixed camera distance.
    for attempt in range(12):
        cam.location=focus+offset;aim(cam,focus);bpy.context.view_layer.update()
        uv=[world_to_camera_view(s,cam,q) for q in v]
        limits=[min(q.x for q in uv),max(q.x for q in uv),min(q.y for q in uv),max(q.y for q in uv)]
        if limits[0]>.035 and limits[1]<.965 and limits[2]>.035 and limits[3]<.965:break
        offset*=1.12
    cam.data.dof.focus_distance=(cam.location-focus).length
    cam.keyframe_insert(data_path='location',frame=f);cam.keyframe_insert(data_path='rotation_euler',frame=f);cam.data.keyframe_insert(data_path='dof.focus_distance',frame=f)
    bounds.append(limits)
assert all(a>.015 and b<.985 and c>.015 and d<.985 for a,b,c,d in bounds),str(bounds)
s.render.engine='CYCLES';s.cycles.device='CPU';s.cycles.samples=int(os.environ.get('STORY_SAMPLES','24'));s.cycles.use_denoising=False
for layer in s.view_layers:layer.cycles.use_denoising=False
s.render.image_settings.file_format='PNG'
s.render.filepath=str(p/'output/frames/frame_')
pathlib.Path('output/scene.json').write_text(json.dumps({'vertices':len(verts),'bones':list(groups),'weighted_vertices':counts,'nonrigid_delta_m':delta,'camera_bounds':bounds,'production':production,'rendered_range':[start,end],'rig_type':'heuristic spatial skinning; not artist-authored','renderer':'Cycles CPU'},indent=2))
s.frame_start=start;s.frame_end=end;s.frame_set(start)
bpy.ops.file.pack_all()
bpy.ops.wm.save_as_mainfile(filepath=str(p/'output/episode.blend'))
bpy.ops.render.render(animation=True)
