import bpy, pathlib, json
p=pathlib.Path.cwd()
s=bpy.context.scene
rig=bpy.data.objects['DuckRig']
duck=next(o for o in rig.children if o.type=='MESH')
def floor():
    bpy.context.view_layer.update()
    ev=duck.evaluated_get(bpy.context.evaluated_depsgraph_get())
    m=ev.to_mesh()
    z=min((ev.matrix_world@v.co).z for v in m.vertices)
    ev.to_mesh_clear()
    return z
before=[];after=[]
for f in range(1,121):
    s.frame_set(f)
    z=floor();before.append(z)
    rig.location.z+=.001-z
    rig.keyframe_insert(data_path='location',frame=f)
    after.append(floor())
assert max(abs(z-.001) for z in after)<.0001
s.frame_set(56)
s.render.filepath=str(p/'output/contact_frame.png')
bpy.ops.render.render(write_still=True)
bpy.ops.file.pack_all()
bpy.ops.wm.save_as_mainfile(filepath=str(p/'output/contact.blend'))
(p/'output/contact_audit.json').write_text(json.dumps(dict(frames=120,before_min=min(before),before_max=max(before),after_min=min(after),after_max=max(after),scope='vertical mesh contact only; foot sliding and gait not validated'),indent=2))
