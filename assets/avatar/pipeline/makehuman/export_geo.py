import bpy, numpy as np, sys
bpy.ops.wm.open_mainfile(filepath=sys.argv[-2])
h = bpy.data.objects['Human']; rig = bpy.data.objects['Human.rig']
dg = bpy.context.evaluated_depsgraph_get()
for m in h.modifiers:
    if m.type == 'MASK': m.show_viewport = False
dg = bpy.context.evaluated_depsgraph_get()
ev = h.evaluated_get(dg); me = ev.to_mesh()
me.calc_loop_triangles()
V = np.array([v.co[:] for v in me.vertices], np.float32)
N = np.array([v.normal[:] for v in me.vertices], np.float32)
T = np.array([t.vertices[:] for t in me.loop_triangles], np.int32)
TL = np.array([t.loops[:] for t in me.loop_triangles], np.int32)
uv = np.zeros((len(me.loops), 2), np.float32); me.uv_layers.active.data.foreach_get('uv', uv.ravel())
B = {b.name: (np.array(b.head_local), np.array(b.tail_local)) for b in rig.data.bones}
FL = np.zeros((len(V), 3), np.float32)
for gi, gname in enumerate(('scalp', 'ears', 'lips')):
    idx = h.vertex_groups[gname].index
    for v in me.vertices:
        ov = h.data.vertices[v.index] if False else None
    for v in h.data.vertices:
        for g in v.groups:
            if g.group == idx and v.index < len(V): FL[v.index, gi] = g.weight
np.savez(sys.argv[-1], FL=FL, V=V, N=N, T=T, TUV=uv[TL], eyeL=B['eye.L'][0], eyeR=B['eye.R'][0], head=B['head'][0], jaw=B['jaw'][0])
print(len(V), len(T), 'eyes', B['eye.L'][0], B['eye.R'][0])
