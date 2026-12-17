"""Build the rigged avatar in Blender (geometry, materials, rig, weights) and save avatar.blend."""
import bpy, bmesh, math, sys, random
import numpy as np
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree
from PIL import Image

D = sys.argv[-1]
rng = np.random.default_rng(3); random.seed(3)
COLS = np.load(f'{D}/colors.npy'); SKIN = COLS[:3]

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene; sc.render.fps = 30
COL = sc.collection


def link(o):
    COL.objects.link(o); return o


def fast_mesh(name, V, F, smooth=True):
    V = np.asarray(V, np.float32); F = np.asarray(F, np.int32)
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(V)); me.vertices.foreach_set('co', V.ravel())
    nl = F.shape[1]
    me.loops.add(F.size); me.loops.foreach_set('vertex_index', F.ravel())
    me.polygons.add(len(F)); me.polygons.foreach_set('loop_start', (np.arange(len(F)) * nl).astype(np.int32))
    me.update(calc_edges=True)
    me.polygons.foreach_set('use_smooth', np.full(len(F), smooth))
    return link(bpy.data.objects.new(name, me))


def bm_obj(name, bm, smooth=True):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    me.polygons.foreach_set('use_smooth', np.full(len(me.polygons), smooth))
    return link(bpy.data.objects.new(name, me))


def set_uv(me, uv, name='UVMap'):
    l = me.uv_layers.get(name) or me.uv_layers.new(name=name)
    l.data.foreach_set('uv', np.asarray(uv, np.float32).ravel())


def apply_mods(o):
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
    o.modifiers.clear(); old = o.data; o.data = me; bpy.data.meshes.remove(old)


def solidify(o, t, off=1.0):
    m = o.modifiers.new('s', 'SOLIDIFY'); m.thickness = t; m.offset = off; apply_mods(o)


def bevel_sub(o, levels=1):
    m = o.modifiers.new('sub', 'SUBSURF'); m.levels = levels; apply_mods(o)


# ------------------------------------------------------------------ materials
IMGS = {}


def img(name, noncolor=False):
    if name not in IMGS:
        i = bpy.data.images.load(f'{D}/{name}'); i.pack()
        if noncolor: i.colorspace_settings.name = 'Non-Color'
        IMGS[name] = i
    return IMGS[name]


def make_mat(name, color=(1, 1, 1), tex=None, ntex=None, nuv=None, nstr=1.0, rough=0.5, metal=0.0,
             trans=0.0, coat=0.0, sheen=0.0, cull=False):
    m = bpy.data.materials.new(name)
    try: m.use_nodes = True
    except Exception: pass
    nt = m.node_tree; b = nt.nodes.get('Principled BSDF')
    b.inputs['Base Color'].default_value = (*color, 1)
    b.inputs['Roughness'].default_value = rough
    b.inputs['Metallic'].default_value = metal
    if trans: b.inputs['Transmission Weight'].default_value = trans; b.inputs['IOR'].default_value = 1.5
    if coat: b.inputs['Coat Weight'].default_value = coat; b.inputs['Coat Roughness'].default_value = 0.03
    if sheen: b.inputs['Sheen Weight'].default_value = sheen
    if tex:
        t = nt.nodes.new('ShaderNodeTexImage'); t.image = img(tex)
        if color != (1, 1, 1):
            mix = nt.nodes.new('ShaderNodeMix'); mix.data_type = 'RGBA'; mix.blend_type = 'MULTIPLY'
            mix.inputs['Factor'].default_value = 1.0
            nt.links.new(t.outputs['Color'], mix.inputs['A']); mix.inputs['B'].default_value = (*color, 1)
            nt.links.new(mix.outputs['Result'], b.inputs['Base Color'])
        else:
            nt.links.new(t.outputs['Color'], b.inputs['Base Color'])
    if ntex:
        t = nt.nodes.new('ShaderNodeTexImage'); t.image = img(ntex, True)
        nm = nt.nodes.new('ShaderNodeNormalMap'); nm.inputs['Strength'].default_value = nstr
        if nuv:
            uvn = nt.nodes.new('ShaderNodeUVMap'); uvn.uv_map = nuv
            nt.links.new(uvn.outputs['UV'], t.inputs['Vector']); nm.uv_map = nuv
        nt.links.new(t.outputs['Color'], nm.inputs['Color']); nt.links.new(nm.outputs['Normal'], b.inputs['Normal'])
    m.use_backface_culling = cull
    return m


M = {}
M['face'] = make_mat('Skin_Face', tex='face_albedo.jpg', ntex='skin_normal.jpg', nuv='UVDetail', nstr=0.6, rough=0.45, cull=True)
M['skin'] = make_mat('Skin_Body', color=tuple(SKIN * 0.97), tex='skin_albedo.jpg', ntex='skin_normal.jpg', nstr=0.35, rough=0.47)
M['skin'].node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (1, 1, 1, 1)
# skin_albedo already carries the tone; drop the multiply
for n in list(M['skin'].node_tree.nodes):
    if n.type == 'MIX':
        nt = M['skin'].node_tree; t = [l.from_node for l in n.inputs['A'].links][0]
        nt.links.new(t.outputs['Color'], nt.nodes['Principled BSDF'].inputs['Base Color']); nt.nodes.remove(n)
M['scalp'] = make_mat('Scalp', tex='scalp_albedo.jpg', rough=0.6, cull=True)
M['hair'] = make_mat('Hair_Strands', tex='hair_albedo.jpg', rough=0.42)
M['eye'] = make_mat('Eye', tex='eye_albedo.jpg', rough=0.15, coat=1.0)
M['shirt'] = make_mat('Tactical_Shirt', color=(0.62, 0.62, 0.66), tex='fabric_albedo.jpg', ntex='fabric_normal.jpg', nstr=0.8, rough=0.85, sheen=0.25)
M['pants'] = make_mat('Cargo_Pants', color=(0.55, 0.55, 0.60), tex='fabric_albedo.jpg', ntex='fabric_normal.jpg', nstr=1.0, rough=0.88, sheen=0.2)
M['gear'] = make_mat('Webbing_Gear', color=(0.028, 0.030, 0.025), ntex='fabric_normal.jpg', nstr=1.4, rough=0.78)
M['boot'] = make_mat('Boots', color=(0.075, 0.060, 0.040), ntex='fabric_normal.jpg', nstr=0.7, rough=0.72)
M['glove'] = make_mat('Gloves', color=(0.035, 0.036, 0.04), ntex='fabric_normal.jpg', nstr=0.9, rough=0.6)
M['pad'] = make_mat('Knee_Pads', color=(0.025, 0.027, 0.03), ntex='skin_normal.jpg', nstr=0.4, rough=0.55)
M['metal'] = make_mat('Gunmetal', color=(0.32, 0.32, 0.34), rough=0.28, metal=1.0)
M['plastic'] = make_mat('Black_Plastic', color=(0.02, 0.02, 0.022), rough=0.35)
M['lens'] = make_mat('Lens_Glass', color=(1, 1, 1), rough=0.02, trans=1.0)

# ------------------------------------------------------------------ head
HC = Vector((0.0, 0.0, 1.685))
g = lambda d, s: math.exp(-(d / s) ** 2)


def smoothstep(a, b, x):
    t = min(1.0, max(0.0, (x - a) / (b - a))); return t * t * (3 - 2 * t)


def sculpt(x, y, z):
    X = x * 0.073; Y = y * (0.090 if y < 0 else 0.100); Z = z * (0.112 if z > 0 else 0.112)
    if z < 0:
        t = -z
        X *= 1 - 0.20 * t ** 1.8
        Y *= (1 - 0.45 * t ** 1.5) if y > 0 else (1 - 0.10 * t ** 2)
    if y < 0:
        Y *= 1 - 0.18 * x * x
        if z > 0: Y *= 1 - 0.08 * z
    wf = max(0.0, -y) ** 2
    ax = abs(X)
    if -0.045 < Z < 0.004: a = 0.005 + 0.019 * (min(1, (0.004 - Z) / 0.049)) ** 1.5
    elif Z <= -0.045: a = 0.024 * math.exp(-((Z + 0.045) / 0.006) ** 2)
    else: a = 0.005 * math.exp(-((Z - 0.004) / 0.01) ** 2)
    sx = 0.0065 + 0.006 * min(1, max(0, -Z / 0.045))
    bump = a * g(X, sx)
    bump += 0.007 * g(ax - 0.015, 0.006) * g(Z + 0.040, 0.007)           # nostril wings
    bump += 0.0065 * g(X, 0.021) * g(Z + 0.058, 0.006)                  # upper lip
    bump += 0.0065 * g(X, 0.019) * g(Z + 0.072, 0.007)                  # lower lip
    bump -= 0.0018 * g(X, 0.022) * g(Z + 0.0655, 0.0022)                # lip line
    bump += 0.007 * g(X, 0.020) * g(Z + 0.094, 0.011)                   # chin
    bump += 0.005 * g(ax - 0.032, 0.020) * g(Z - 0.022, 0.008)          # brow ridge
    bump += 0.006 * g(ax - 0.046, 0.015) * g(Z + 0.028, 0.015)          # cheekbones
    bump -= 0.006 * g(ax - 0.032, 0.014) * g(Z - 0.002, 0.012)          # orbit
    Y -= bump * wf
    return X, Y, Z


bm = bmesh.new()
bmesh.ops.create_uvsphere(bm, u_segments=160, v_segments=120, radius=1.0)
for v in bm.verts:
    v.co = Vector(sculpt(*v.co))
bm.normal_update()
bvh = BVHTree.FromBMesh(bm)
EYE_R = 0.012
EYES = {}
for side, sx in (('L', 1), ('R', -1)):
    ex, ez = sx * 0.032, 0.0
    hit = bvh.ray_cast(Vector((ex, -0.3, ez)), Vector((0, 1, 0)))[0]
    EYES[side] = dict(open=Vector((ex, hit.y, ez)), c=Vector((ex, hit.y + 0.0025 + EYE_R, ez)))
for v in bm.verts:
    X, Y, Z = v.co
    if Y > -0.03: continue
    for e in EYES.values():
        d = math.sqrt(((X - e['open'].x) / 0.0138) ** 2 + ((Z - e['open'].z) / 0.0056) ** 2)
        v.co.y += 0.009 * (1 - smoothstep(0.7, 1.25, d))
bm.normal_update()
bvh = BVHTree.FromBMesh(bm)

# photo projection: the photo shows the head yawed to its left and pitched up
YAW, PITCH = math.radians(22), math.radians(20)
RV = Matrix.Rotation(-PITCH, 3, 'X') @ Matrix.Rotation(YAW, 3, 'Z')
cz = lambda p: complex((RV @ p).x, -(RV @ p).z)
IMG_L, IMG_R = complex(150, 170), complex(247, 170)   # face_lvl pixel coords, char right eye = image left
zl, zr = cz(EYES['R']['open']), cz(EYES['L']['open'])
A_ = (IMG_R - IMG_L) / (zr - zl); B_ = IMG_L - A_ * zl
proj = lambda p: A_ * cz(Vector((-abs(p.x), p.y, p.z))) + B_
for nm, p, obs in (('nose', bvh.ray_cast(Vector((0, -.3, -.044)), Vector((0, 1, 0)))[0], (220, 210)),
                   ('mouth', bvh.ray_cast(Vector((0, -.3, -.065)), Vector((0, 1, 0)))[0], (220, 265)),
                   ('chin', bvh.ray_cast(Vector((0, -.3, -.104)), Vector((0, 1, 0)))[0], (200, 345))):
    w = proj(p); print(f'{nm}: proj ({w.real:.0f},{w.imag:.0f}) obs {obs}')

HL_A = [0, 0.6, 1.1, 1.3, 1.45, 1.55, 1.85, 2.05, 2.4, math.pi]
HL_Z = [0.046, 0.039, 0.028, 0.020, -0.030, 0.022, 0.022, -0.045, -0.070, -0.075]


def azim(p): return math.atan2(p.x / 0.073, -p.y / 0.09)


def is_scalp(p): return p.z > float(np.interp(abs(azim(p)), HL_A, HL_Z))


def jaw_w(p): return smoothstep(-0.060, -0.074, p.z) * smoothstep(0.045, 0.0, p.y)


bm.faces.ensure_lookup_table()
uv0 = bm.loops.layers.uv.new('UVMap'); uv1 = bm.loops.layers.uv.new('UVDetail')
mat_idx = []
for f in bm.faces:
    c = f.calc_center_median()
    if is_scalp(c):
        mat_idx.append(1)
        us = [(azim(l.vert.co) / (2 * math.pi) + 0.5) * 4 for l in f.loops]
        if max(us) - min(us) > 2: us = [u + 4 if u < 2 else u for u in us]
        for l, u in zip(f.loops, us):
            hz = l.vert.co.z - float(np.interp(abs(azim(l.vert.co)), HL_A, HL_Z))
            ramp = 0.025 + 0.035 * min(1.0, max(0.0, (abs(azim(l.vert.co)) - 1.0) / 0.6))
            l[uv0].uv = (u, min(0.99, max(0.01, hz / ramp)))
    else:
        mat_idx.append(0)
        fn = f.normal.copy(); fn.x = -abs(fn.x) if c.x > 0 else fn.x
        facing = -(RV @ fn).y
        for l in f.loops:
            if facing > 0.2:
                w = proj(l.vert.co); l[uv0].uv = (w.real / 400, 1 - w.imag / 400)
            else:
                l[uv0].uv = (0.01 + 0.07 * (azim(l.vert.co) / (2 * math.pi) + 0.5), 0.01 + 0.07 * (l.vert.co.z + 0.13) / 0.25)
    us = [azim(l.vert.co) * 0.085 / 0.025 for l in f.loops]
    if max(us) - min(us) > 5: us = [u + 2 * math.pi * 0.085 / 0.025 if u < 0 else u for u in us]
    for l, u in zip(f.loops, us): l[uv1].uv = (u, l.vert.co.z / 0.025)
for f, mi in zip(bm.faces, mat_idx): f.material_index = mi
head_local = [v.co.copy() for v in bm.verts]
head_tris = [[l.vert.index for l in f.loops] for f in bm.faces]
for v in bm.verts: v.co += HC
head = bm_obj('Head', bm)
head.data.materials.append(M['face']); head.data.materials.append(M['scalp'])
HEAD_BVH = BVHTree.FromPolygons([v + HC for v in head_local], head_tris)

# ------------------------------------------------------------------ body (skin modifier)
nodes = {}; edges = []; radii = {}


def N(name, p, r, parent=None):
    k = 1.1 if any(t in name for t in ('index', 'middle', 'ring', 'pinky', 'th', 'palm', 'wri')) and not name.startswith('thm') else (1.0 if name.startswith('neck') else 1.22)
    nodes[name] = p; radii[name] = (r[0] * k, r[1] * k)
    if parent: edges.append((parent, name))


N('pelvis', (0, 0.0, 0.97), (0.170, 0.170))
N('waist', (0, 0.0, 1.10), (0.160, 0.150), 'pelvis')
N('chest', (0, 0.0, 1.27), (0.195, 0.175), 'waist')
N('upchest', (0, 0.0, 1.41), (0.190, 0.160), 'chest')
N('neckb', (0, 0.012, 1.505), (0.052, 0.052), 'upchest')
N('neckm', (0, 0.014, 1.575), (0.046, 0.048), 'neckb')
N('neckt', (0, 0.010, 1.655), (0.042, 0.044), 'neckm')
FING = {'index': (-0.024, 0.785, 0.825, 0.860, 0.0090), 'middle': (-0.008, 0.790, 0.835, 0.875, 0.0092),
        'ring': (0.008, 0.785, 0.825, 0.860, 0.0088), 'pinky': (0.022, 0.775, 0.805, 0.835, 0.0078)}
for s, sx in (('L', 1), ('R', -1)):
    N('sho' + s, (sx * 0.17, 0, 1.45), (0.066, 0.066), 'upchest')
    N('uarm' + s, (sx * 0.31, 0, 1.45), (0.060, 0.058), 'sho' + s)
    N('elb' + s, (sx * 0.45, 0, 1.45), (0.050, 0.050), 'uarm' + s)
    N('farm' + s, (sx * 0.58, 0, 1.45), (0.047, 0.043), 'elb' + s)
    N('wri' + s, (sx * 0.70, 0, 1.45), (0.026, 0.020), 'farm' + s)
    N('palm' + s, (sx * 0.745, 0, 1.45), (0.040, 0.014), 'wri' + s)
    for f, (fy, b0, b1, b2, fr) in FING.items():
        N(f + '0' + s, (sx * b0, fy, 1.45), (fr, fr), 'palm' + s)
        N(f + '1' + s, (sx * b1, fy, 1.45), (fr * 0.92, fr * 0.92), f + '0' + s)
        N(f + '2' + s, (sx * b2, fy, 1.45), (fr * 0.8, fr * 0.8), f + '1' + s)
    N('th0' + s, (sx * 0.725, -0.025, 1.44), (0.012, 0.012), 'wri' + s)
    N('th1' + s, (sx * 0.760, -0.050, 1.435), (0.0105, 0.0105), 'th0' + s)
    N('th2' + s, (sx * 0.790, -0.066, 1.43), (0.009, 0.009), 'th1' + s)
    N('hip' + s, (sx * 0.09, 0, 0.93), (0.100, 0.100), 'pelvis')
    N('thm' + s, (sx * 0.095, 0, 0.73), (0.088, 0.088), 'hip' + s)
    N('kne' + s, (sx * 0.10, 0, 0.52), (0.063, 0.065), 'thm' + s)
    N('calf' + s, (sx * 0.10, 0.012, 0.36), (0.066, 0.066), 'kne' + s)
    N('ank' + s, (sx * 0.10, 0.015, 0.10), (0.052, 0.055), 'calf' + s)
    N('ball' + s, (sx * 0.10, -0.095, 0.040), (0.050, 0.035), 'ank' + s)
    N('toe' + s, (sx * 0.10, -0.150, 0.038), (0.045, 0.030), 'ball' + s)
    N('heel' + s, (sx * 0.10, 0.045, 0.040), (0.042, 0.035), 'ank' + s)
names = list(nodes); idx = {n: i for i, n in enumerate(names)}
me = bpy.data.meshes.new('Body'); me.from_pydata([nodes[n] for n in names], [(idx[a], idx[b]) for a, b in edges], [])
body = link(bpy.data.objects.new('Body', me))
sk = body.modifiers.new('skin', 'SKIN'); sk.use_smooth_shade = True; sk.branch_smoothing = 0.6
for n, sv in zip(names, me.skin_vertices[0].data):
    sv.radius = radii[n]
me.skin_vertices[0].data[idx['pelvis']].use_root = True
sub = body.modifiers.new('sub', 'SUBSURF'); sub.levels = 2
apply_mods(body)

print('body verts', len(body.data.vertices))
body.data.polygons.foreach_set('use_smooth', np.full(len(body.data.polygons), True))

for k in ('skin', 'shirt', 'pants', 'glove', 'boot'):
    body.data.materials.append(M[k])
bme = body.data
for p in bme.polygons:
    c = p.center; ax = abs(c.x)
    if c.z < 0.25 and ax < 0.2: mi = 4
    elif c.z < 1.0 and ax < 0.25: mi = 2
    elif ax > 0.695 and c.z > 1.3:
        tip = any(ax > FING[f][2] + 0.002 and abs(c.y - FING[f][0]) < 0.014 for f in FING) or (c.y < -0.05 and ax > 0.765)
        mi = 0 if tip else 3
    elif ax > 0.53 and c.z > 1.3: mi = 0
    elif c.z > 1.505 and ax < 0.1: mi = 0
    else: mi = 1
    p.material_index = mi
# metric box-mapped UVs for tiling textures
uvs = np.zeros((len(bme.loops), 2), np.float32)
for p in bme.polygons:
    n = p.normal; a = np.argmax(np.abs(n)); tile = 0.025 if p.material_index in (0,) else 0.04
    for li in p.loop_indices:
        co = bme.vertices[bme.loops[li].vertex_index].co
        ax2 = [i for i in range(3) if i != a]
        uvs[li] = (co[ax2[0]] / tile, co[ax2[1]] / tile)
set_uv(bme, uvs)
BODY_BVH = BVHTree.FromObject(body, bpy.context.evaluated_depsgraph_get())


def surf(origin, direction, offset=0.0, bvh=None):
    bvh = bvh or BODY_BVH
    d = Vector(direction).normalized(); o = Vector(origin)
    hit = bvh.ray_cast(o - d * 0.6, d)
    if hit[0] is None: return None, None
    return hit[0] + d * offset, hit[1]


# ------------------------------------------------------------------ armature
arm_d = bpy.data.armatures.new('Rig'); rig = link(bpy.data.objects.new('Avatar', arm_d))
bpy.context.view_layer.objects.active = rig; rig.select_set(True)
bpy.ops.object.mode_set(mode='EDIT')
EB = arm_d.edit_bones


def B(name, h, t, parent=None, deform=True, roll=0.0):
    b = EB.new(name); b.head = h; b.tail = t; b.roll = roll; b.use_deform = deform
    if parent: b.parent = EB[parent]
    return b


B('root', (0, 0, 0), (0, 0.15, 0), deform=False)
B('hips', (0, 0, 0.97), (0, 0, 1.10), 'root')
B('spine', (0, 0, 1.10), (0, 0, 1.27), 'hips')
B('chest', (0, 0, 1.27), (0, 0, 1.46), 'spine')
B('neck', (0, 0.012, 1.49), (0, 0.010, 1.595), 'chest')
B('head', (0, 0.010, 1.595), (0, 0.010, 1.815), 'neck')
B('jaw', HC + Vector((0, 0.005, -0.03)), HC + Vector((0, -0.07, -0.10)), 'head')
for s, e in EYES.items():
    c = e['c'] + HC
    B('eye.' + s, c, c + Vector((0, -0.03, 0)), 'head', deform=False)
    B('lid.' + s, c, c + Vector((0, -0.03, 0)), 'head', deform=False)
for s, sx in (('L', 1), ('R', -1)):
    B('shoulder.' + s, (sx * 0.02, 0, 1.45), (sx * 0.17, 0, 1.45), 'chest')
    B('upper_arm.' + s, (sx * 0.17, 0, 1.45), (sx * 0.45, 0, 1.45), 'shoulder.' + s)
    B('forearm.' + s, (sx * 0.45, 0, 1.45), (sx * 0.70, 0, 1.45), 'upper_arm.' + s)
    B('hand.' + s, (sx * 0.70, 0, 1.45), (sx * 0.775, 0, 1.45), 'forearm.' + s)
    for f, (fy, b0, b1, b2, fr) in FING.items():
        B(f'{f}1.{s}', (sx * b0, fy, 1.45), (sx * b1, fy, 1.45), 'hand.' + s)
        B(f'{f}2.{s}', (sx * b1, fy, 1.45), (sx * (b2 + 0.008), fy, 1.45), f'{f}1.{s}')
    B('thumb1.' + s, (sx * 0.725, -0.025, 1.44), (sx * 0.760, -0.050, 1.435), 'hand.' + s)
    B('thumb2.' + s, (sx * 0.760, -0.050, 1.435), (sx * 0.797, -0.070, 1.43), 'thumb1.' + s)
    B('thigh.' + s, (sx * 0.09, 0, 0.93), (sx * 0.10, 0, 0.52), 'hips')
    B('shin.' + s, (sx * 0.10, 0, 0.52), (sx * 0.10, 0.015, 0.10), 'thigh.' + s)
    B('foot.' + s, (sx * 0.10, 0.015, 0.10), (sx * 0.10, -0.095, 0.04), 'shin.' + s)
    B('toe.' + s, (sx * 0.10, -0.095, 0.04), (sx * 0.10, -0.16, 0.038), 'foot.' + s)
SEGS = {b.name: (b.head.copy(), b.tail.copy()) for b in EB if b.use_deform}
bpy.ops.object.mode_set(mode='OBJECT')


def seg_dist(P, a, b):
    a = np.array(a); b = np.array(b); ab = b - a
    t = np.clip(((P - a) @ ab) / (ab @ ab), 0, 1)
    return np.linalg.norm(P - (a + t[:, None] * ab), axis=1)


def skin_to(o, bones, power=7, top=4):
    V = np.array([v.co[:] for v in o.data.vertices])
    Dm = np.stack([np.maximum(seg_dist(V, *SEGS[b]), 0.004) for b in bones], 1)
    W = Dm ** -power
    if W.shape[1] > top:
        thr = -np.sort(-W, 1)[:, top - 1:top]; W[W < thr] = 0
    W /= W.sum(1, keepdims=True)
    for j, b in enumerate(bones):
        vg = o.vertex_groups.new(name=b)
        for i in np.nonzero(W[:, j] > 0.002)[0]: vg.add([int(i)], float(W[i, j]), 'REPLACE')
    attach_arm(o)


def attach_arm(o):
    m = o.modifiers.new('Armature', 'ARMATURE'); m.object = rig; o.parent = rig


BODY_BONES = [b for b in SEGS if b not in ('head', 'jaw')]
skin_to(body, BODY_BONES)
# head mesh weights: head + jaw
vg_h = head.vertex_groups.new(name='head'); vg_j = head.vertex_groups.new(name='jaw')
for i, p in enumerate(head_local):
    w = jaw_w(p)
    vg_h.add([i], 1 - w, 'REPLACE')
    if w > 0: vg_j.add([i], w, 'REPLACE')
attach_arm(head)

KD = KDTree(len(body.data.vertices))
for v in body.data.vertices: KD.insert(v.co, v.index)
KD.balance()
BODY_W = [{body.vertex_groups[g.group].name: g.weight for g in v.groups} for v in body.data.vertices]


def skin_like_body(o):
    groups = {}
    for v in o.data.vertices:
        _, i, _ = KD.find(o.matrix_world @ v.co)
        for gname, w in BODY_W[i].items():
            vg = groups.get(gname) or o.vertex_groups.new(name=gname); groups[gname] = vg
            vg.add([v.index], w, 'REPLACE')
    attach_arm(o)


def bone_parent(o, bone):
    bpy.context.view_layer.update()
    mw = o.matrix_world.copy()
    o.parent = rig; o.parent_type = 'BONE'; o.parent_bone = bone
    bpy.context.view_layer.update(); o.matrix_world = mw


# ------------------------------------------------------------------ helpers for gear
def tube(pts, r, closed=False, segs=8, taper=None):
    pts = [Vector(p) for p in pts]; n = len(pts)
    V = []; F = []
    prev_nrm = None
    for i, p in enumerate(pts):
        t = (pts[(i + 1) % n] - pts[i - 1]) if closed else (pts[min(i + 1, n - 1)] - pts[max(i - 1, 0)])
        t.normalize()
        nrm = (Vector((0, 0, 1)) if abs(t.z) < 0.9 else Vector((1, 0, 0))).cross(t).normalized() if prev_nrm is None else (prev_nrm - t * prev_nrm.dot(t)).normalized()
        prev_nrm = nrm; bi = t.cross(nrm)
        rr = r * (taper[i] if taper else 1)
        for k in range(segs):
            a = 2 * math.pi * k / segs
            V.append(p + (nrm * math.cos(a) + bi * math.sin(a)) * rr)
    rings = n if closed else n - 1
    for i in range(rings):
        j = (i + 1) % n
        for k in range(segs):
            F.append((i * segs + k, i * segs + (k + 1) % segs, j * segs + (k + 1) % segs, j * segs + k))
    return V, F


def strip(points, normals, width, upvec=None):
    """ribbon following a surface path; width across, lying on the surface"""
    V = []; F = []
    for i, (p, n) in enumerate(zip(points, normals)):
        t = points[min(i + 1, len(points) - 1)] - points[max(i - 1, 0)]
        side = (upvec if upvec is not None else t.cross(n)).normalized()
        V += [p - side * width / 2, p + side * width / 2]
        if i: F.append((2 * i - 2, 2 * i - 1, 2 * i + 1, 2 * i))
    return V, F


def box(name, center, size, normal, up=Vector((0, 0, 1)), mat=None, bev=0.004):
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts: v.co = Vector((v.co.x * size[0], v.co.y * size[1], v.co.z * size[2]))
    o = bm_obj(name, bm, smooth=False)
    nrm = Vector(normal).normalized(); x = Vector(up).cross(nrm).normalized(); z = nrm.cross(x)
    R = Matrix((x, -nrm, z)).transposed()   # local -Y faces outward
    o.matrix_world = Matrix.Translation(center) @ R.to_4x4()
    m = o.modifiers.new('b', 'BEVEL'); m.width = bev; m.segments = 2
    bpy.context.view_layer.update(); apply_mods(o)
    o.data.transform(o.matrix_world); o.matrix_world = Matrix()
    if mat: o.data.materials.append(mat)
    return o


GEAR = []


def ring_around(center, axis_z, height_dir, r_off, width, n=72, axis='Z', mat=None, name='ring', gap=None):
    pts = []; nrms = []
    c = Vector(center)
    for k in range(n + 1):
        a = 2 * math.pi * k / n
        if gap and abs(math.atan2(math.sin(a - gap[0]), math.cos(a - gap[0]))) < gap[1]: continue
        if axis == 'Z': d = Vector((math.sin(a), -math.cos(a), 0))
        else: d = Vector((0, -math.cos(a), math.sin(a)))
        p, nm = surf(c + d * 0.6, -d, -r_off)
        if p is None: continue
        pts.append(p); nrms.append(d)
    V, F = strip(pts, nrms, width, upvec=Vector((0, 0, 1)) if axis == 'Z' else Vector((1, 0, 0)))
    o = fast_mesh(name, V, F); solidify(o, 0.004)
    if mat: o.data.materials.append(mat)
    GEAR.append(o); return o


# belt + buckle + pouches
ring_around((0, 0.0, 1.02), None, None, 0.006, 0.048, mat=M['gear'], name='Duty_Belt')
p, n = surf((0, 0, 1.02), (0, 1, 0), -0.012)
GEAR.append(box('Belt_Buckle', p, (0.05, 0.012, 0.042), (0, -1, 0), mat=M['metal'], bev=0.003))
for k, ang in enumerate((35, -35, 70, -70, 150)):
    a = math.radians(ang); d = Vector((math.sin(a), -math.cos(a), 0))
    p, nm = surf(Vector((0, 0, 1.01)) + d * 0.6, -d, -0.03)
    o = box(f'Pouch_{k}', p, (0.065, 0.040, 0.085), d, mat=M['gear'], bev=0.006); GEAR.append(o)
    pf, _ = surf(Vector((0, 0, 1.045)) + d * 0.6, -d, -0.052)
    GEAR.append(box(f'Pouch_Flap_{k}', pf, (0.069, 0.006, 0.03), d, mat=M['gear'], bev=0.003))
# harness: shoulder straps over the top, chest + back straps
for sx in (1, -1):
    pts = []; nr = []
    for z in np.linspace(1.04, 1.36, 14):
        p, nm = surf((sx * 0.095, 0, z), (0, 1, 0), -0.005); pts.append(p); nr.append(Vector((0, -1, 0)))
    for phi in np.linspace(0.15, math.pi - 0.15, 16):
        d = Vector((0, -math.cos(phi), math.sin(phi)))
        p, nm = surf(Vector((sx * 0.105, 0, 1.38)) + d * 0.5, -d, -0.005)
        if p is not None: pts.append(p); nr.append(d)
    for z in np.linspace(1.36, 1.04, 14):
        p, nm = surf((sx * 0.095, 0, z), (0, -1, 0), -0.005); pts.append(p); nr.append(Vector((0, 1, 0)))
    V, F = strip(pts, nr, 0.045); o = fast_mesh(f'Harness_Strap_{sx}', V, F); solidify(o, 0.005)
    o.data.materials.append(M['gear']); GEAR.append(o)
for z, yd in ((1.28, 1), (1.30, -1)):
    pts = []; nr = []
    for x in np.linspace(-0.12, 0.12, 16):
        p, nm = surf((x, 0, z), (0, yd, 0), -0.010); pts.append(p); nr.append(Vector((0, -yd, 0)))
    V, F = strip(pts, nr, 0.035, upvec=Vector((0, 0, 1))); o = fast_mesh('Harness_Cross', V, F); solidify(o, 0.005)
    o.data.materials.append(M['gear']); GEAR.append(o)
p, n = surf((0.10, 0, 1.33), (0, 1, 0), -0.03)
GEAR.append(box('Radio', p, (0.05, 0.035, 0.09), (0, -1, 0), mat=M['plastic'], bev=0.005))
V, F = tube([p + Vector((0.012, 0, 0.04)), p + Vector((0.012, 0, 0.12))], 0.004, segs=8)
o = fast_mesh('Radio_Antenna', V, F); o.data.materials.append(M['plastic']); GEAR.append(o)
# chest pockets under the harness
for sx in (1, -1):
    p, n = surf((sx * 0.065, 0, 1.33), (0, 1, 0), -0.004)
    GEAR.append(box(f'Chest_Pocket_{sx}', p, (0.075, 0.006, 0.085), (0, -1, 0), mat=M['shirt'], bev=0.003))
# shirt collar (open at the front) and rolled sleeve cuffs
for k, (z, off) in enumerate(((1.505, 0.006), (1.530, 0.004))):
    ring_around((0, 0.012, z), None, None, off, 0.03, mat=M['shirt'], name=f'Collar_{k}', gap=(0, 0.35))
for sx in (1, -1):
    ring_around((sx * 0.535, 0, 1.45), None, None, 0.006, 0.05, axis='X', mat=M['shirt'], name=f'Sleeve_Roll_{sx}')
# right-thigh holster rig, cargo pocket on the left thigh, knee pads
for z in (0.80, 0.68):
    ring_around((-0.095, 0, z), None, None, 0.005, 0.035, mat=M['gear'], name='Thigh_Strap')
p, n = surf((-0.10, 0, 0.75), (1, 0, 0), -0.04)
GEAR.append(box('Thigh_Holster', p, (0.07, 0.055, 0.19), (-1, 0, 0), mat=M['gear'], bev=0.01))
p2, _ = surf((-0.12, 0, 0.98), (1, 0, 0), -0.01)
V, F = strip([p2, p + Vector((-0.03, 0, 0.09))], [Vector((-1, 0, 0))] * 2, 0.03)
o = fast_mesh('Drop_Strap', V, F); solidify(o, 0.004); o.data.materials.append(M['gear']); GEAR.append(o)
p, n = surf((0.10, 0, 0.70), (-1, 0, 0), -0.012)
GEAR.append(box('Cargo_Pocket', p, (0.10, 0.022, 0.13), (1, 0, 0), mat=M['pants'], bev=0.008))
for sx in (1, -1):
    pts = []
    U = np.linspace(-0.045, 0.045, 10); Z = np.linspace(0.46, 0.60, 12)
    V = []
    for z in Z:
        for u in U:
            p, n = surf((sx * 0.10 + u, 0, z), (0, 1, 0), -0.004); V.append(p)
    F = [(j * 10 + i, j * 10 + i + 1, (j + 1) * 10 + i + 1, (j + 1) * 10 + i) for j in range(11) for i in range(9)]
    o = fast_mesh('Knee_Pad', V, F); solidify(o, 0.012); bevel_sub(o); o.data.materials.append(M['pad']); GEAR.append(o)
for o in GEAR: skin_like_body(o)

# ------------------------------------------------------------------ ears
for s, sx in (('L', 1), ('R', -1)):
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=24, radius=1)
    for v in bm.verts:
        x, y, z = v.co
        X, Y, Z = x * 0.009, y * 0.019, z * 0.031
        if x > 0: X -= 0.006 * math.exp(-((y + 0.1) ** 2 + (z + 0.1) ** 2) / 0.25)   # concha
        X += 0.003 * max(0, 1 - (y * y + z * z)) * 0  # keep
        v.co = Vector((X, Y, Z))
    o = bm_obj('Ear_' + s, bm)
    o.data.transform(Matrix.Rotation(math.radians(-12), 4, 'X'))
    if sx < 0: o.data.transform(Matrix.Scale(-1, 4, Vector((1, 0, 0)))); o.data.flip_normals()
    o.location = HC + Vector((sx * 0.072, 0.012, -0.020))
    o.data.materials.append(M['skin']); bone_parent(o, 'head')

# ------------------------------------------------------------------ eyes, lids, lashes
for s, e in EYES.items():
    bm = bmesh.new(); bm.loops.layers.uv.new('UVMap'); bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=32, radius=EYE_R, calc_uvs=True)
    bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(math.radians(90), 3, 'X'))
    o = bm_obj('Eye_' + s, bm); o.location = e['c'] + HC; o.data.materials.append(M['eye']); bone_parent(o, 'eye.' + s)
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=32, radius=EYE_R + 0.0009)
    bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(math.radians(90), 3, 'X'))
    kill = [v for v in bm.verts if v.co.z < -0.3 * EYE_R or v.co.normalized().dot(Vector((0, -1, 0))) < -0.15]
    bmesh.ops.delete(bm, geom=kill, context='VERTS')
    bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(math.radians(-72), 3, 'X'))
    o = bm_obj('Eyelid_' + s, bm); solidify(o, 0.0007); o.location = e['c'] + HC
    o.data.materials.append(M['skin']); bone_parent(o, 'lid.' + s)
LV = []; LF = []; LUV = []
for s, e in EYES.items():
    for k, al in enumerate(np.linspace(math.radians(15), math.radians(165), 80)):
        x = e['open'].x + 0.0150 * math.cos(al) * (1 if s == 'L' else -1); z = e['open'].z + 0.0060 * math.sin(al)
        h = HEAD_BVH.ray_cast(Vector((x, -0.4, z)) + HC, Vector((0, 1, 0)))[0]
        if h is None: continue
        outward = (x - e['open'].x) * 0.15
        pts = [h, h + Vector((outward, -0.0024, 0.0008)), h + Vector((outward * 1.4, -0.0040, 0.0028))]
        V, F = strip(pts, [Vector((0, -1, 0))] * 3, 0.00025)
        base = len(LV); LV += V; LF += [tuple(i + base for i in f) for f in F]
        u = random.random(); LUV += [(u, 0)] * 2 + [(u, 0.5)] * 2 + [(u, 1)] * 2
lash = fast_mesh('Eyelashes', LV, LF); lash.data.materials.append(M['hair']); bone_parent(lash, 'head')

# ------------------------------------------------------------------ glasses
LENS_HW, LENS_HH, LENS_R = 0.0215, 0.0165, 0.011
nose_y = HEAD_BVH.ray_cast(HC + Vector((0, -0.4, 0.004)), Vector((0, 1, 0)))[0].y
LY = min(EYES['L']['open'].y + HC.y - 0.014, nose_y - 0.006)


def rrect(cx, cz, y, hw, hh, r, n=18):
    pts = []
    for (qx, qz, a0) in ((hw - r, hh - r, 0), (-(hw - r), hh - r, 90), (-(hw - r), -(hh - r), 180), (hw - r, -(hh - r), 270)):
        for k in range(n):
            a = math.radians(a0 + 90 * k / (n - 1))
            pts.append(Vector((cx + qx + r * math.cos(a), y, cz + qz + r * math.sin(a))))
    return pts


GV = []; GF = []; GM = []


def gadd(V, F, mi):
    b = len(GV); GV.extend(V); GF.extend([tuple(i + b for i in f) for f in F]); GM.extend([mi] * len(F))


lens_V = []; lens_F = []
for s, sx in (('L', 1), ('R', -1)):
    cx = sx * 0.0320; lcz = HC.z + 0.002
    pts = rrect(cx, lcz, LY, LENS_HW, LENS_HH, LENS_R)
    for p in pts: p.y += 30 * (p.x - cx) ** 2 * 0 + 0.0
    V, F = tube(pts, 0.0011, closed=True, segs=6); gadd(V, F, 0)
    b = len(lens_V); lens_V += [Vector((cx, LY, lcz))] + pts
    lens_F += [(b, b + 1 + k, b + 1 + (k + 1) % len(pts)) for k in range(len(pts))]
    # temple: from outer rim to above the ear, then hooking down behind it
    hinge = Vector((sx * (0.0320 + LENS_HW), LY, lcz + 0.008))
    tp = [hinge, hinge + Vector((sx * 0.006, 0.004, 0)), HC + Vector((sx * 0.077, -0.04, 0.010)),
          HC + Vector((sx * 0.078, 0.005, 0.006)), HC + Vector((sx * 0.074, 0.025, -0.012)), HC + Vector((sx * 0.068, 0.033, -0.03))]
    V, F = tube(tp, 0.0013, segs=6); gadd(V, F, 1)
    # nose pad
    padc = Vector((sx * 0.0085, LY + 0.006, lcz - 0.010))
    V, F = tube([padc + Vector((0, 0, -0.004)), padc + Vector((0, 0, 0.004))], 0.002, segs=6); gadd(V, F, 0)
bridge = [Vector((-0.0100, LY, HC.z + 0.014)), Vector((0, LY - 0.003, HC.z + 0.017)), Vector((0.0100, LY, HC.z + 0.014))]
V, F = tube(bridge, 0.0011, segs=6); gadd(V, F, 0)
glasses = fast_mesh('Glasses_Frame', GV, [list(f) for f in GF])
glasses.data.materials.append(M['metal']); glasses.data.materials.append(M['plastic'])
glasses.data.polygons.foreach_set('material_index', np.array(GM, np.int32))
bone_parent(glasses, 'head')
lens = fast_mesh('Glasses_Lenses', lens_V, lens_F); lens.data.materials.append(M['lens']); bone_parent(lens, 'head')

# ------------------------------------------------------------------ hair strands (pompadour + skin fade)
HV = np.array([p[:] for p in head_local]); HT = []
for f in head_tris:
    for k in range(1, len(f) - 1): HT.append((f[0], f[k], f[k + 1]))
HT = np.array(HT)
a_, b_, c_ = HV[HT[:, 0]], HV[HT[:, 1]], HV[HT[:, 2]]
cen = (a_ + b_ + c_) / 3
area = 0.5 * np.linalg.norm(np.cross(b_ - a_, c_ - a_), axis=1)
scalp_mask = np.array([is_scalp(Vector(c)) for c in cen])


def sample(mask, n):
    pr = area * mask; pr = pr / pr.sum()
    t = rng.choice(len(HT), n, p=pr)
    r1 = np.sqrt(rng.random(n)); r2 = rng.random(n)
    P = (1 - r1)[:, None] * a_[t] + (r1 * (1 - r2))[:, None] * b_[t] + (r1 * r2)[:, None] * c_[t]
    Nn = np.cross(b_[t] - a_[t], c_[t] - a_[t]); Nn /= np.linalg.norm(Nn, axis=1, keepdims=True)
    return P, Nn, t


def nrmz(v): return v / np.linalg.norm(v, axis=-1, keepdims=True)


def grow(P, Nn, L, lift, comb, S, width, jitter, clump=None):
    n = len(P)
    pts = [P - Nn * 0.0005]
    cur = pts[0].copy()
    jit = rng.normal(0, 1, (n, 3)) * jitter
    for i in range(S):
        t = (i + 0.5) / S
        d = nrmz(Nn * (lift[:, None] * (1 - t) ** 2) + comb * (1 - (1 - t) ** 2) + jit * t)
        cur = cur + d * (L / S)[:, None]
        # keep strands outside the skull (ellipsoid approx) with a little volume
        e = np.array([0.077, 0.0, 0.118]); ry = np.where(cur[:, 1] < 0, 0.096, 0.104)
        r = np.sqrt((cur[:, 0] / e[0]) ** 2 + (cur[:, 1] / ry) ** 2 + (np.maximum(cur[:, 2], -0.2) / e[2]) ** 2)
        mn = 1.0 + 0.004 * (i + 1)
        cur = np.where((r < mn)[:, None], cur * (mn / np.maximum(r, 1e-6))[:, None], cur)
        pts.append(cur.copy())
    pts = np.stack(pts, 1)       # n, S+1, 3
    if clump is not None:
        ci, amt = clump
        guide = pts[ci]
        tt = np.linspace(0, 1, S + 1)[None, :, None]
        pts = pts + (guide - guide[:, :1] + pts[:, :1] - pts) * 0.65 * tt + (guide - pts) * 0.30 * tt ** 1.5
    tang = np.gradient(pts, axis=1); side = nrmz(np.cross(tang, Nn[:, None, :]))
    w = (width[:, None] * (1 - 0.85 * np.linspace(0, 1, S + 1))[None, :])[..., None]
    V = np.stack([pts - side * w / 2, pts + side * w / 2], 2).reshape(n, (S + 1) * 2, 3)
    base = (np.arange(n) * (S + 1) * 2)[:, None]
    k = np.arange(S)[None, :]
    F = np.stack([base + 2 * k, base + 2 * k + 1, base + 2 * k + 3, base + 2 * k + 2], -1).reshape(-1, 4)
    u = np.repeat(rng.random(n), (S + 1) * 2).reshape(n, S + 1, 2)
    v = np.repeat(np.linspace(0.02, 0.98, S + 1)[None, :, None], 2, 2).repeat(n, 0)
    UV = np.stack([u, v], -1).reshape(-1, 2)
    NR = nrmz(V.reshape(-1, 3) - np.array([0, 0.005, -0.01]))
    return V.reshape(-1, 3), F, UV, NR


def tangent_dir(Nn, d):
    d = np.broadcast_to(d, Nn.shape)
    return nrmz(d - Nn * np.sum(d * Nn, 1, keepdims=True))


def top_w(P):
    return np.clip((0.064 - np.abs(P[:, 0])) / 0.012, 0, 1) * np.clip((P[:, 2] - 0.015) / 0.03, 0, 1)


parts = []
# long top hair
P, Nn, _ = sample(scalp_mask, 60000)
tw = top_w(P); keep = tw > 0.15; P, Nn, tw = P[keep], Nn[keep], tw[keep]
sel = rng.choice(len(P), min(24000, len(P)), replace=False); P, Nn, tw = P[sel], Nn[sel], tw[sel]
n = len(P)
front = np.clip((-P[:, 1] - 0.02) / 0.06, 0, 1)
L = (0.034 + 0.022 * front + 0.008 * rng.random(n)) * (0.45 + 0.55 * tw)
lift = 0.25 + 1.1 * front
comb = tangent_dir(Nn, np.array([0, 1.0, 0.12])) + np.c_[np.sign(P[:, 0]) * 0.18, np.zeros(n), np.zeros(n)]
ncl = 450; cidx = rng.choice(n, ncl, replace=False)
kd = KDTree(ncl)
for i, c in enumerate(cidx): kd.insert(P[c], i)
kd.balance()
ci = np.array([cidx[kd.find(p)[1]] for p in P])
parts.append(grow(P, Nn, L, lift, nrmz(comb), 7, np.full(n, 0.00075), 0.12, clump=(ci, 0.5)))
# short fade on sides/back
P, Nn, _ = sample(scalp_mask, 70000)
tw = top_w(P); keep = tw < 0.6; P, Nn = P[keep], Nn[keep]
sel = rng.choice(len(P), min(24000, len(P)), replace=False); P, Nn = P[sel], Nn[sel]
n = len(P)
h = np.clip((P[:, 2] + 0.07) / 0.10, 0, 1)
L = 0.0018 + 0.010 * h ** 1.5 + 0.001 * rng.random(n)
comb = tangent_dir(Nn, np.array([0, 0.5, -1.0]))
parts.append(grow(P, Nn, L, np.full(n, 0.15), comb, 2, np.full(n, 0.00055), 0.3))
V = np.concatenate([p[0] for p in parts]); F = np.concatenate([parts[0][1], parts[1][1] + len(parts[0][0])])
UV = np.concatenate([p[2] for p in parts]); NR = np.concatenate([p[3] for p in parts])
hair = fast_mesh('Hair', V + np.array(HC[:]), F)
set_uv(hair.data, UV[np.array([l.vertex_index for l in hair.data.loops])])
hair.data.normals_split_custom_set_from_vertices([tuple(n) for n in NR])
hair.data.materials.append(M['hair']); bone_parent(hair, 'head')
print('hair verts', len(V))

# ------------------------------------------------------------------ beard / moustache stubble from photo darkness
photo = np.asarray(Image.open(f'{D}/face_lvl.png').convert('L')).astype(np.float32) / 255
fmask = np.asarray(Image.open(f'{D}/face_mask.png').resize((400, 400))).astype(np.float32) / 255
lower = np.array([(Vector(c).z < -0.035 and Vector(c).y < -0.02 and not is_scalp(Vector(c))) for c in cen])
P, Nn, _ = sample(lower, 40000)
ok = []
for i, p in enumerate(P):
    w = proj(Vector(p)); x, y = int(w.real), int(w.imag)
    if not (0 <= x < 400 and 0 <= y < 400) or fmask[y, x] < 0.6: ok.append(False); continue
    loc = photo[max(0, y - 12):y + 12, max(0, x - 12):x + 12]
    ok.append(photo[y, x] < 0.50 and photo[y, x] < np.percentile(loc, 60))
ok = np.array(ok) & (P[:, 2] > -0.098); P, Nn = P[ok], Nn[ok]; n = len(P)
must = (P[:, 2] > -0.062) & (P[:, 2] < -0.045)
L = np.where(must, 0.0045, 0.0022) * (0.7 + 0.6 * rng.random(n))
comb = tangent_dir(Nn, np.array([0, 0, -1.0])) + np.c_[np.sign(P[:, 0]) * 0.3, np.zeros(n), np.zeros(n)]
bv, bf, buv, bnr = grow(P, Nn, L, np.full(n, 0.6), nrmz(comb), 2, np.full(n, 0.00035), 0.3)
beard = fast_mesh('Beard_Stubble', bv + np.array(HC[:]), bf)
beard.data.normals_split_custom_set_from_vertices([tuple(x) for x in bnr])
set_uv(beard.data, buv[np.array([l.vertex_index for l in beard.data.loops])])
beard.data.materials.append(M['hair'])
vh = beard.vertex_groups.new(name='head'); vj = beard.vertex_groups.new(name='jaw')
for i, p in enumerate(bv):
    w = jaw_w(Vector(p)); vh.add([i], 1 - w, 'REPLACE')
    if w > 0: vj.add([i], w, 'REPLACE')
attach_arm(beard)
print('beard strands', n)

for o in list(COL.objects):
    if o.type == 'MESH' and o.data.uv_layers and o.data.uv_layers[0].name != 'UVMap':
        pass
bpy.ops.wm.save_as_mainfile(filepath=f'{D}/avatar.blend')
print('saved')
