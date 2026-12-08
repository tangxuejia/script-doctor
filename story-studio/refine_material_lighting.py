"""Single-frame forest material and lighting refinement on the accepted geometry.
Does not change rig, camera, animation, or claim commercial acceptance.
"""
import bpy, pathlib, json
from mathutils import Vector

out=pathlib.Path("output").resolve()
out.mkdir(exist_ok=True)
s=bpy.context.scene
s.frame_set(56)
bpy.context.view_layer.update()
rig=bpy.data.objects["DuckRig"]
duck=next(o for o in rig.children if o.type=="MESH" and not o.name.startswith("Duck short down"))
bank=bpy.data.objects["Forest terrain bank"]
ground=max((o for o in s.objects if o.type=="MESH" and o!=bank and o!=duck and o.parent!=rig and len(o.data.materials)),key=lambda o:o.dimensions.x*o.dimensions.y)
assert ground!=duck and bank.data.materials and ground.data.materials
span=max(duck.dimensions)
assert .02<span<5
# Reuse texture rather than replacing it: blend into damp earth / moss patches.
done={}
for ob in (ground,bank):
    original=ob.data.materials[0]
    if original.name in done:
        ob.data.materials[0]=done[original.name]
        continue
    m=original.copy()
    m.name="Forest floor layered | "+original.name
    m.use_nodes=True
    t=m.node_tree;n=t.nodes;l=t.links
    bs=next(x for x in n if x.type=="BSDF_PRINCIPLED")
    geom=n.new("ShaderNodeNewGeometry")
    geom.label="World-space terrain variation"
    noise=n.new("ShaderNodeTexNoise");noise.inputs["Scale"].default_value=4/span
    noise.inputs["Detail"].default_value=4;noise.inputs["Roughness"].default_value=.72
    l.new(geom.outputs["Position"],noise.inputs["Vector"])
    ramp=n.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements.remove(ramp.color_ramp.elements[1])
    points=[(0,(.030,.015,.006,1)),(.34,(.065,.035,.012,1)),(.50,(.13,.075,.027,1)),(.65,(.115,.16,.039,1)),(1,(.23,.30,.086,1))]
    for i,(p,c) in enumerate(points):
        el=ramp.color_ramp.elements[0] if i==0 else ramp.color_ramp.elements.new(p)
        el.position=p;el.color=c
    l.new(noise.outputs["Fac"],ramp.inputs["Fac"])
    base=bs.inputs["Base Color"];mix=n.new("ShaderNodeMixRGB");mix.blend_type="MIX";mix.inputs[0].default_value=.72
    if base.is_linked:l.new(base.links[0].from_socket,mix.inputs[1])
    else:mix.inputs[1].default_value=base.default_value
    l.new(ramp.outputs["Color"],mix.inputs[2]);l.new(mix.outputs["Color"],base)
    # Small world-space relief, preserve original connected normal if present.
    fine=n.new("ShaderNodeTexNoise");fine.inputs["Scale"].default_value=95/span;fine.inputs["Detail"].default_value=2
    l.new(geom.outputs["Position"],fine.inputs["Vector"])
    bump=n.new("ShaderNodeBump");bump.inputs["Strength"].default_value=.30;bump.inputs["Distance"].default_value=span*.004
    l.new(fine.outputs["Fac"],bump.inputs["Height"])
    normal=bs.inputs["Normal"]
    if normal.is_linked:l.new(normal.links[0].from_socket,bump.inputs["Normal"])
    l.new(bump.outputs["Normal"],normal)
    if not bs.inputs["Roughness"].is_linked:bs.inputs["Roughness"].default_value=.87
    ob.data.materials[0]=m;done[original.name]=m
# Separate key, cool fill and warm rim; keep background from becoming uniformly lit.
focus=sum((duck.matrix_world@Vector(v) for v in duck.bound_box),Vector((0,0,0)))/8
front=s.camera.matrix_world.translation-focus;front.z=0;front.normalize()
side=Vector((-front.y,front.x,0))
existing=[o for o in s.objects if o.type=="LIGHT"]
old={}
for ob in existing:
    if ob.data.type in {"AREA","POINT","SUN","SPOT"}:
        old[ob.name]=float(ob.data.energy)
        ob.data.energy*=.62
def area(name,position,energy,color,size,target):
    d=bpy.data.lights.new(name,"AREA");d.energy=energy*span*span;d.color=color;d.shape="DISK";d.size=size*span
    ob=bpy.data.objects.new(name,d);s.collection.objects.link(ob)
    ob.location=position;ob.rotation_euler=(target-position).to_track_quat("-Z","Y").to_euler()
    return ob
up=Vector((0,0,1))
area("Story warm key",focus+front*span*1.8-side*span*2.0+up*span*2.8,180,(1,.82,.60),1.8,focus)
area("Story cool fill",focus+front*span*2.2+side*span*1.5+up*span*.8,38,(.70,.84,1),2.0,focus)
area("Story golden rim",focus-front*span*1.5+side*span*.9+up*span*2.1,155,(1,.76,.40),1.1,focus)
# A small broad eye-level reflector; no fabricated eye geometry.
area("Story eye reflector",focus+front*span*2+up*span*.55,12,(1,.95,.87),.42,focus)
s.view_settings.view_transform="AgX"
s.view_settings.look="AgX - Medium High Contrast"
s.render.engine="CYCLES";s.cycles.device="CPU";s.cycles.samples=64;s.cycles.use_denoising=True
for layer in s.view_layers:layer.cycles.use_denoising=True
s.render.resolution_x=540;s.render.resolution_y=960;s.render.resolution_percentage=100
s.render.image_settings.file_format="PNG"
bpy.ops.file.pack_all();bpy.ops.wm.save_as_mainfile(filepath=str(out/"material_lighting.blend"))
s.render.filepath=str(out/"hero.png");bpy.ops.render.render(write_still=True)
audit=dict(frame=56,resolution=[540,960],samples=64,denoising=True,ground=ground.name,bank=bank.name,materials=list(m.name for m in done.values()),previous_lights=old,new_lights=4,animation_changed=False,scope="single still material and light refinement; no subjective approval")
(out/"material_audit.json").write_text(json.dumps(audit,indent=2))
print("MATERIAL_LIGHTING_RENDERED",json.dumps(audit))
