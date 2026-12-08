"""Bounded art-direction pass on the previously accepted performance scene.
Procedural dressing (not additional scanned assets). Preserves all animation.
One hero still only; subjective approval remains a separate gate.
"""
import bpy, math, json, random, pathlib
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from bpy_extras.object_utils import world_to_camera_view

out=pathlib.Path("output").resolve()
out.mkdir(exist_ok=True)
s=bpy.context.scene
rig=bpy.data.objects["DuckRig"]
duck=next(o for o in rig.children if o.type=="MESH" and o.name!="Duck short down (weighted ribbons)")
cam=s.camera
assert cam
rng=random.Random(20261208)
s.frame_set(56)
bpy.context.view_layer.update()
def bounds(obj):
    return [obj.matrix_world@Vector(v) for v in obj.bound_box]
def center(obj):
    return sum(bounds(obj),Vector((0,0,0)))/8
focus=center(duck)
span=max(duck.dimensions)
assert .02<span<5,span
# Keep every sampled character position clear, not merely the hero pose.
path=[]
for f in range(1,121,3):
    s.frame_set(f);bpy.context.view_layer.update()
    b=bounds(duck)
    path.append((sum(b,Vector((0,0,0)))/8,
                 .5*max(max(v.x for v in b)-min(v.x for v in b),max(v.y for v in b)-min(v.y for v in b))+.12*span))
s.frame_set(56);bpy.context.view_layer.update()
front=cam.matrix_world.translation-focus;front.z=0;front.normalize()
side=Vector((-front.y,front.x,0))
# Sample the actual terrain rather than guessing an elevation formula.
bank=bpy.data.objects.get("Forest terrain bank")
assert bank and bank.type=="MESH"
ground=max((o for o in s.objects if o.type=="MESH" and o!=bank and o!=duck and o.parent!=rig and len(o.data.materials)),key=lambda o:o.dimensions.x*o.dimensions.y)
deps=bpy.context.evaluated_depsgraph_get()
surfaces=[]
for o in (ground,bank):
    ev=o.evaluated_get(deps)
    mw=ev.matrix_world.copy()
    surfaces.append((BVHTree.FromObject(o,deps),mw,mw.inverted()))
def land(q):
    hits=[]
    origin=Vector((q.x,q.y,12))
    for tree,mw,inv in surfaces:
        direction=inv.to_3x3()@Vector((0,0,-1))
        hit,normal,idx,d=tree.ray_cast(inv@origin,direction.normalized(),100)
        if hit is not None:
            p=mw@hit
            if abs(p.x-q.x)<.005 and abs(p.y-q.y)<.005:hits.append(p.z)
    return max(hits) if hits else None
def clear(q):
    return all(math.hypot(q.x-c.x,q.y-c.y)>r for c,r in path)
def screen(q):
    p=world_to_camera_view(s,cam,q)
    return p.z>0 and -.15<p.x<1.15 and -.15<p.y<1.15
def material(name,color,roughness=.82):
    m=bpy.data.materials.new(name);m.use_nodes=True
    b=m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value=(*color,1)
    b.inputs["Roughness"].default_value=roughness
    if "Sheen Weight" in b.inputs:b.inputs["Sheen Weight"].default_value=.12
    return m
palette=[
    material("Forest grass shadow",(.028,.072,.016)),
    material("Forest grass olive",(.083,.139,.025)),
    material("Forest grass young",(.15,.24,.045)),
    material("Forest dry ochre",(.22,.12,.036)),
    material("Forest dry umber",(.105,.045,.016)),
    material("Forest leaf green",(.036,.12,.025)),
    material("Forest leaf light",(.088,.21,.041)),
    material("Forest twig",(.061,.028,.012)),
]
class Batch:
    def __init__(self):
        self.v=[];self.f=[];self.m=[]
    def poly(self,points,faces,mat):
        i=len(self.v);self.v.extend(tuple(p) for p in points)
        for f in faces:self.f.append(tuple(i+x for x in f));self.m.append(mat)
    def build(self,name):
        assert self.f,name
        me=bpy.data.meshes.new(name);me.from_pydata(self.v,[],self.f);me.update()
        ob=bpy.data.objects.new(name,me);s.collection.objects.link(ob)
        for m in palette:me.materials.append(m)
        for p,i in zip(me.polygons,self.m):p.material_index=i
        return ob
grass=Batch();litter=Batch();understory=Batch()
def leaf(batch,root,axis,width,length,mat):
    axis=axis.normalized()
    w=axis.cross(Vector((0,0,1)))
    if w.length<.01:w=axis.cross(Vector((1,0,0)))
    w.normalize()
    mid=root+axis*length*.5
    tip=root+axis*length
    ridge=mid+Vector((0,0,width*.14))
    batch.poly([root,mid+w*width*.5,ridge,mid-w*width*.5,tip],
               [(0,1,2),(0,2,3),(1,4,2),(2,4,3)],mat)
def pos(d,x):
    q=focus+front*d+side*x
    z=land(q)
    if z is None:return None
    q.z=z+.002
    return q
clumps=leaves=shrubs=0
for _ in range(14500):
    if clumps>=2200:break
    d=rng.uniform(-7,2.5)*span
    x=rng.uniform(-4.5,4.5)*span
    q=pos(d,x)
    if q is None or not clear(q) or not screen(q):continue
    # Patch density varies organically rather than forming a grid.
    density=.53+.27*math.sin(q.x/span*2.7+q.y/span*1.8)
    if rng.random()>density:continue
    for i in range(rng.randint(3,6)):
        a=rng.random()*math.tau;v=Vector((math.cos(a),math.sin(a),0))
        h=span*rng.uniform(.035,.12)
        w=span*rng.uniform(.003,.009)
        r=q+v*span*rng.uniform(0,.015)
        n=Vector((-v.y,v.x,0))
        m=r+Vector((0,0,h*.59))+v*h*.12
        tip=r+Vector((0,0,h*.91))+v*h*.43
        grass.poly([r-n*w*.5,r+n*w*.5,m+n*w*.28,m-n*w*.28,tip],[(0,1,2,3),(3,2,4)],rng.choices([0,1,2,3],[5,5,2,1])[0])
    clumps+=1
for _ in range(5000):
    if leaves>=1050:break
    q=pos(rng.uniform(-6,2.2)*span,rng.uniform(-4,4)*span)
    if q is None or not clear(q) or not screen(q):continue
    a=rng.random()*math.tau
    leaf(litter,q,Vector((math.cos(a),math.sin(a),rng.uniform(.015,.17))),span*rng.uniform(.012,.035),span*rng.uniform(.035,.095),rng.choice([3,4,4,1]))
    leaves+=1
# Keep taller vegetation behind the character; never add opaque image cards.
for _ in range(100):
    if shrubs>=14:break
    q=pos(rng.uniform(-8,-2.4)*span,rng.choice([-1,1])*rng.uniform(1.1,4.5)*span)
    if q is None or not clear(q):continue
    height=span*rng.uniform(.4,1.2)
    if not screen(q+Vector((0,0,height*.5))):continue
    for j in range(8):
        a=rng.random()*math.tau
        radial=Vector((math.cos(a),math.sin(a),0))
        end=q+radial*height*rng.uniform(.18,.48)+Vector((0,0,height*rng.uniform(.6,1)))
        stem=end-q
        n=radial.cross(Vector((0,0,1)))*span*.008
        understory.poly([q-n,q+n,end],[(0,1,2)],7)
        for k in range(1,8):
            for sign in (-1,1):
                root=q+stem*(k/8)
                axis=radial*.35+Vector((-radial.y,radial.x,.25))*sign+Vector((0,0,.3))
                leaf(understory,root,axis,span*rng.uniform(.055,.11),span*rng.uniform(.11,.23),rng.choice([0,5,5,6]))
    shrubs+=1
assert clumps>=250 and leaves>=100 and shrubs>=2,(clumps,leaves,shrubs)
for b,n in [(grass,"Procedural forest grass"),(litter,"Procedural ground leaf litter"),(understory,"Procedural understory foliage")]:b.build(n)
# A modest warm directional softbox, scaled to the character.
# Preserve original light rig and camera; this is a look-development comparison.
key=bpy.data.lights.new("Warm forest bounce","AREA")
key.energy=45*span*span
key.color=(1,.82,.58);key.shape="DISK";key.size=span*1.2
ko=bpy.data.objects.new("Warm forest bounce",key);s.collection.objects.link(ko)
ko.location=focus+front*span*1.6-side*span*1.5+Vector((0,0,span*2.2))
ko.rotation_euler=(focus-ko.location).to_track_quat("-Z","Y").to_euler()
s.render.engine="CYCLES";s.cycles.device="CPU";s.cycles.samples=64;s.cycles.use_denoising=True
for layer in s.view_layers:layer.cycles.use_denoising=True
s.render.resolution_x=540;s.render.resolution_y=960;s.render.resolution_percentage=100
s.render.image_settings.file_format="PNG"
s.frame_set(56)
bpy.ops.file.pack_all()
bpy.ops.wm.save_as_mainfile(filepath=str(out/"cinematic_forest.blend"))
s.render.filepath=str(out/"hero.png")
bpy.ops.render.render(write_still=True)
audit=dict(frame=56,resolution=[540,960],samples=64,denoising=True,grass_clumps=clumps,fallen_leaves=leaves,understory_shrubs=shrubs,geometry_faces=sum(len(b.f) for b in [grass,litter,understory]),clearance_samples=len(path),assets="Existing scanned assets plus procedural foliage; not new scans",scope="one hero still; animation unchanged; visual approval pending")
(out/"art_audit.json").write_text(json.dumps(audit,indent=2))
print("CINEMATIC_ART",json.dumps(audit))
