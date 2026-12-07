"""Refine verified duck scene; quantify support-foot proxy sliding and add weighted down.
Not a full artistic or gait acceptance test. All distances are in metres."""
import bpy, math, pathlib, json, random, sys
import numpy as np
from mathutils import Vector, Matrix
from bpy_extras.object_utils import world_to_camera_view
p=pathlib.Path.cwd();out=p/'output';out.mkdir(exist_ok=True)
s=bpy.context.scene
rig=bpy.data.objects['DuckRig']
duck=next(o for o in rig.children if o.type=='MESH')
mesh=duck.data
group_indices={g.name:g.index for g in duck.vertex_groups}
assert all(n in group_indices for n in ('Body','Head','Foot.L','Foot.R'))
def weights(v):return {g.group:g.weight for g in v.groups}
vg=[weights(v) for v in mesh.vertices]
h=max(v.co.z for v in mesh.vertices)
# Sample the lowest original vertices strongly influenced by each foot.
# This is a geometric contact proxy, not a biomechanical force measurement.
ids={}
for name in ('Foot.L','Foot.R'):
    gi=group_indices[name]
    pool=[v.index for v in mesh.vertices if vg[v.index].get(gi,0)>.72]
    assert len(pool)>=10,name
    pool.sort(key=lambda i:mesh.vertices[i].co.z)
    ids[name]=pool[:max(10,len(pool)//5)]
def contacts(f):
    s.frame_set(f);bpy.context.view_layer.update()
    ev=duck.evaluated_get(bpy.context.evaluated_depsgraph_get());m=ev.to_mesh()
    zmin=min((ev.matrix_world@v.co).z for v in m.vertices)
    result={}
    for name,pool in ids.items():
        points=sorted([ev.matrix_world@m.vertices[i].co for i in pool],key=lambda x:x.z)
        points=points[:max(4,len(points)//4)]
        result[name]=sum(points,Vector((0,0,0)))/len(points)
    ev.to_mesh_clear();return result,zmin
base={};feet={};floor={}
for f in range(1,121):
    feet[f],floor[f]=contacts(f);base[f]=rig.location.copy()
walk_start,walk_end=37,84
support={};last=None
for f in range(walk_start,walk_end+1):
    ranked=sorted(feet[f],key=lambda n:feet[f][n].z)
    if last is not None and feet[f][last].z<=feet[f][ranked[0]].z+.0015:ranked=[last]
    support[f]=ranked[0];last=ranked[0]
# Reduce horizontal displacement during contiguous support phases.
offset={};acc=Vector((0,0,0))
pairs=[]
for f in range(1,121):
    if f in support and f-1 in support and support[f]==support[f-1]:
        name=support[f]
        step=feet[f][name]-feet[f-1][name];step.z=0
        if step.length>.025:step*=.025/step.length
        acc-=step;pairs.append((f,name))
    offset[f]=acc.copy()
assert pairs
travel=(base[walk_end]-base[walk_start]);travel.z=0
assert travel.length>.02
# Bound deviations from the original trajectory and preserve forward travel.
scale=min(.85,.065/max(.00001,max(q.length for q in offset.values())))
direction=travel.normalized()
advance=(offset[walk_end]-offset[walk_start]).dot(direction)
if advance<0:scale=min(scale,.25*travel.length/(-advance))
assert scale>=0
for f in range(1,121):
    s.frame_set(f);rig.location=base[f]+offset[f]*scale
    rig.keyframe_insert(data_path='location',frame=f)
# Restore ground contact after all position changes.
after={};heights={}
for f in range(1,121):
    _,z=contacts(f);rig.location.z+=.001-z
    rig.keyframe_insert(data_path='location',frame=f)
    after[f],heights[f]=contacts(f)
def slip(data):
    return sum(Vector((data[f][name].x-data[f-1][name].x,data[f][name].y-data[f-1][name].y)).length for f,name in pairs)
before_slip=slip(feet);after_slip=slip(after)
assert before_slip>1e-6
ratio=1-after_slip/before_slip
assert max(abs(z-.001) for z in heights.values())<.0001
s.frame_set(walk_end);end=rig.location.copy();s.frame_set(walk_start);newtravel=end-rig.location;newtravel.z=0
audit=dict(scope='support-foot geometric proxy, not IK or full gait approval',frames=120,walk=[walk_start,walk_end],support_pairs=len(pairs),slip_before_mm=before_slip*1000,slip_after_mm=after_slip*1000,reduction=ratio,trajectory_before_mm=travel.length*1000,trajectory_after_mm=newtravel.length*1000,forward_ratio=newtravel.dot(direction)/travel.length,correction_scale=scale,ground_error_mm=max(abs(z-.001) for z in heights.values())*1000,technical_target_pass=bool(ratio>=.20 and newtravel.dot(direction)/travel.length>=.75))
(out/'slip_audit.json').write_text(json.dumps(audit,indent=2))
print('SLIP_METRICS',json.dumps(audit))
# Create a short down layer on the original rest mesh.
# Use real imported base-color UVs to keep eyes, orange bill and feet clean.
mesh.calc_loop_triangles()
uv=mesh.uv_layers.active
assert uv,'Original asset UV missing'
images={}
for i,mat in enumerate(mesh.materials):
    if not mat or not mat.use_nodes:continue
    bs=next((n for n in mat.node_tree.nodes if n.type=='BSDF_PRINCIPLED'),None)
    if not bs:continue
    linked=bs.inputs['Base Color'].links
    n=linked[0].from_node if linked else None
    if not n or n.type!='TEX_IMAGE' or not n.image:
        n=next((x for x in mat.node_tree.nodes if x.type=='TEX_IMAGE' and x.image and any(k in x.image.name.lower() for k in ('diff','base','albedo','color'))),None)
    if not n or not n.image:continue
    im=n.image;w,hh=im.size;assert w>16 and hh>16
    ar=np.empty(w*hh*4,dtype=np.float32);im.pixels.foreach_get(ar)
    images[i]=(ar.reshape(hh,w,4),w,hh)
assert images,'Original color texture unavailable'
triangles=[t for t in mesh.loop_triangles if t.material_index in images and t.area>1e-10]
areas=np.array([t.area for t in triangles],dtype=np.float64);areas/=areas.sum()
rng=np.random.default_rng(4208)
chosen=rng.choice(len(triangles),size=95000,p=areas)
verts=[];faces=[];mats=[];strand_weights=[];accepted=0
# These are tapered, crossed ribbon microstrands, not simulated groomed feathers.
target=20000
colors=[(.60,.37,.10),(.72,.47,.15),(.81,.57,.22),(.88,.68,.35),(.93,.77,.48),(.96,.85,.64)]
for ti in chosen:
    t=triangles[int(ti)]
    u,v=rng.random(2)
    if u+v>1:u=1-u;v=1-v
    coeff=(1-u-v,u,v)
    vi=list(t.vertices);vs=[mesh.vertices[i] for i in vi]
    root=sum((q.co*a for q,a in zip(vs,coeff)),Vector((0,0,0)))
    if root.z<h*.34:continue
    texuv=sum((uv.data[li].uv*a for li,a in zip(t.loops,coeff)),Vector((0,0)))
    ar,w,hh=images[t.material_index]
    color=ar[int((texuv.y%1)*(hh-1)),int((texuv.x%1)*(w-1)),:3]
    r,g,b=map(float,color)
    # Reject bill/feet (orange), eyes (dark), and low saturation background.
    if not (r>.18 and g>.12 and g/r>.70 and b/r<.96 and b/r>.16):continue
    normal=sum((q.normal*a for q,a in zip(vs,coeff)),Vector((0,0,0))).normalized()
    if normal.length<.9:continue
    tangent=normal.cross(Vector((0,0,1)))
    if tangent.length<.01:tangent=normal.cross(Vector((1,0,0)))
    tangent.normalize();bitangent=normal.cross(tangent).normalized()
    angle=float(rng.uniform(0,math.tau));direction=tangent*math.cos(angle)+bitangent*math.sin(angle)
    side=normal.cross(direction).normalized()
    length=float(rng.uniform(.0022,.0053))
    width=float(rng.uniform(.00015,.00030))
    start=root+normal*.00009;middle=start+normal*length*.55+direction*length*.16;tip=start+normal*length+direction*length*.37
    basei=len(verts)
    for axis in (side,direction):
        j=len(verts)
        verts.extend([start-axis*width*.5,start+axis*width*.5,middle+axis*width*.25,middle-axis*width*.25,tip])
        faces.extend([(j,j+1,j+2,j+3),(j+3,j+2,j+4)])
        shade=max(0,min(len(colors)-1,int((g/r-.70)/.30*len(colors))))
        mats.extend([shade,shade])
    blend={}
    for i,a in zip(vi,coeff):
        for gi,wgt in vg[i].items():blend[gi]=blend.get(gi,0)+a*wgt
    total=sum(blend.values())
    assert total>.9
    strand_weights.append((list(range(basei,basei+10)),{gi:wgt/total for gi,wgt in blend.items() if wgt>1e-6}))
    accepted+=1
    if accepted>=target:break
assert accepted>=10000,accepted
downmesh=bpy.data.meshes.new('Duck down geometry');downmesh.from_pydata(verts,[],faces);downmesh.update()
down=bpy.data.objects.new('Duck short down (weighted ribbons)',downmesh);s.collection.objects.link(down)
down.parent=rig;down.matrix_parent_inverse=duck.matrix_parent_inverse.copy();down.matrix_basis=duck.matrix_basis.copy()
for i,c in enumerate(colors):
    mat=bpy.data.materials.new('Down shade %d'%i);mat.use_nodes=True
    bs=mat.node_tree.nodes.get('Principled BSDF');bs.inputs['Base Color'].default_value=(*c,1);bs.inputs['Roughness'].default_value=.82
    if 'Sheen Weight' in bs.inputs:bs.inputs['Sheen Weight'].default_value=.32
    if 'Specular IOR Level' in bs.inputs:bs.inputs['Specular IOR Level'].default_value=.22
    downmesh.materials.append(mat)
for poly,i in zip(downmesh.polygons,mats):poly.material_index=i;poly.use_smooth=True
dst={g.index:down.vertex_groups.new(name=g.name) for g in duck.vertex_groups}
for inds,blend in strand_weights:
    for gi,wgt in blend.items():
        if gi in dst:dst[gi].add(inds,wgt,'REPLACE')
mod=down.modifiers.new('Same animated skeleton','ARMATURE');mod.object=rig
assert len(down.vertex_groups)>=4
(out/'down_audit.json').write_text(json.dumps(dict(strands=accepted,vertices=len(verts),faces=len(faces),length_mm=[2.2,5.3],skin_groups=[g.name for g in down.vertex_groups],scope='short weighted micro-ribbon down; no dynamics or artist groom'),indent=2))
# A raised forest bank removes the flat horizon. Use the existing ground shader.
s.frame_set(56);bpy.context.view_layer.update()
cam=s.camera;focus=rig.location.copy();focus.z=0
front=cam.location-focus;front.z=0;front.normalize();side=Vector((-front.y,front.x,0))
ground=max((o for o in s.objects if o.type=='MESH' and len(o.data.materials)),key=lambda o:o.dimensions.x*o.dimensions.y)
assert ground!=duck and ground.data.materials
def elevation(depth,lateral):
    t=max(0,min(1,(-depth-.65)/3.7))
    return t*(.65+.18*math.sin(lateral*.9+depth*.35)+.15*math.cos(depth*1.35-lateral*.5))
terrainverts=[];terrainfaces=[];nx=48;ny=28
for iy in range(ny+1):
    d=-.65-iy*8/ny
    for ix in range(nx+1):
        x=-5+ix*10/nx
        q=focus+front*d+side*x;q.z=elevation(d,x)-.003;terrainverts.append(tuple(q))
for y in range(ny):
    for x in range(nx):
        a=y*(nx+1)+x;terrainfaces.append((a,a+1,a+nx+2,a+nx+1))
bankmesh=bpy.data.meshes.new('Forest bank');bankmesh.from_pydata(terrainverts,[],terrainfaces);bankmesh.update()
bank=bpy.data.objects.new('Forest terrain bank',bankmesh);s.collection.objects.link(bank)
bankmesh.materials.append(ground.data.materials[0])
for poly in bankmesh.polygons:poly.use_smooth=True
# Populate background with linked original scan meshes; preserve all alpha materials.
def moss_obj(o):
    return o.type=='MESH' and any(m and m.use_nodes and any(n.type=='TEX_IMAGE' and n.image and 'moss_01_diff' in (n.image.name+' '+n.image.filepath).lower() for n in m.node_tree.nodes) for m in o.data.materials)
sources=[o for o in s.objects if moss_obj(o)]
assert sources,'Expected repaired moss meshes'
seed=max(sources,key=lambda o:o.dimensions.length)
m=seed.matrix_world.copy()
pts=[m@Vector(q) for q in seed.bound_box]
center=Vector((sum(q.x for q in pts)/8,sum(q.y for q in pts)/8,min(q.z for q in pts)))
span=max(seed.dimensions);assert span>.00001
rand=random.Random(84)
for i in range(48):
    d=rand.uniform(-6,-1);x=rand.uniform(-3.7,3.7);z=elevation(d,x)
    q=focus+front*d+side*x;q.z=z
    c=seed.copy();c.parent=None;s.collection.objects.link(c)
    c.matrix_world=Matrix.Translation(q)@Matrix.Rotation(rand.random()*math.tau,4,'Z')@Matrix.Scale(rand.uniform(.13,.36)/span,4)@Matrix.Translation(-center)@m
# Save packed scene and render controlled hero and 12 contiguous movement frames.
s.render.engine='CYCLES';s.cycles.device='CPU';s.cycles.samples=64;s.cycles.use_denoising=True
for layer in s.view_layers:layer.cycles.use_denoising=True
s.render.image_settings.file_format='PNG';s.render.resolution_x=540;s.render.resolution_y=960;s.render.resolution_percentage=100
s.frame_set(56);bpy.ops.file.pack_all();bpy.ops.wm.save_as_mainfile(filepath=str(out/'performance.blend'))
s.render.filepath=str(out/'hero.png');bpy.ops.render.render(write_still=True)
(out/'frames').mkdir(exist_ok=True)
s.render.resolution_x=360;s.render.resolution_y=640;s.cycles.samples=24;s.frame_start=49;s.frame_end=60
s.render.filepath=str(out/'frames/frame_');bpy.ops.render.render(animation=True)
(out/'visual_audit.json').write_text(json.dumps(dict(scene='raised forest bank + 48 linked scanned vegetation meshes',hero=[540,960],motion_frames=[49,60],fps=12,denoising=True,subjective_quality='pending inspection'),indent=2))
