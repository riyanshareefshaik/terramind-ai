"""Stage 2: PBR materials, recolours, hair cards (pompadour + fade), beard strands. Saves stage2.blend."""
import sys, os, math, random
import bpy, numpy as np
from mathutils import Vector
from mathutils.kdtree import KDTree
from mathutils.bvhtree import BVHTree
from PIL import Image, ImageFilter

D = sys.argv[-2]; OUT = sys.argv[-1]
MPFB_DATA = '/root/.config/blender/5.3/extensions/.user/user_default/mpfb/data'
TEX = f'{D}/tex'
bpy.ops.wm.open_mainfile(filepath=f'{D}/stage1.blend')
rng = np.random.default_rng(5); random.seed(5)
H = bpy.data.objects['Human']; RIG = bpy.data.objects['Human.rig']
OBJ = {o.name.replace('Human.', ''): o for o in bpy.data.objects}


# ------------------------------------------------------------------ material helpers
def load(path, noncolor=False):
    i = bpy.data.images.load(path); i.pack()
    if noncolor: i.colorspace_settings.name = 'Non-Color'
    return i


def pbr(name, albedo=None, normal=None, nstr=1.0, mr=None, rough=0.5, metal=0.0, color=None, alpha_mask=False,
        coat=0.0, sss=0.0, trans=0.0, alpha=None, uvmap=None):
    m = bpy.data.materials.new(name); nt = m.node_tree; b = nt.nodes['Principled BSDF']
    b.inputs['Roughness'].default_value = rough; b.inputs['Metallic'].default_value = metal
    if color: b.inputs['Base Color'].default_value = (*color, 1)
    if coat: b.inputs['Coat Weight'].default_value = coat; b.inputs['Coat Roughness'].default_value = 0.05
    if sss:
        b.inputs['Subsurface Weight'].default_value = sss
        b.inputs['Subsurface Radius'].default_value = (1.0, 0.35, 0.15); b.inputs['Subsurface Scale'].default_value = 0.012
    if trans: b.inputs['Transmission Weight'].default_value = trans
    if alpha is not None: b.inputs['Alpha'].default_value = alpha; m.surface_render_method = 'BLENDED'
    if albedo:
        t = nt.nodes.new('ShaderNodeTexImage'); t.image = albedo
        nt.links.new(t.outputs['Color'], b.inputs['Base Color'])
        if alpha_mask:
            r = nt.nodes.new('ShaderNodeMath'); r.operation = 'ROUND'
            nt.links.new(t.outputs['Alpha'], r.inputs[0]); nt.links.new(r.outputs[0], b.inputs['Alpha'])
            m.surface_render_method = 'DITHERED'
    if normal:
        t = nt.nodes.new('ShaderNodeTexImage'); t.image = normal
        nm = nt.nodes.new('ShaderNodeNormalMap'); nm.inputs['Strength'].default_value = nstr
        nt.links.new(t.outputs['Color'], nm.inputs['Color']); nt.links.new(nm.outputs['Normal'], b.inputs['Normal'])
    if mr:
        t = nt.nodes.new('ShaderNodeTexImage'); t.image = mr
        sp = nt.nodes.new('ShaderNodeSeparateColor')
        nt.links.new(t.outputs['Color'], sp.inputs['Color']); nt.links.new(sp.outputs['Green'], b.inputs['Roughness'])
    m.use_backface_culling = False
    return m


def set_mat(o, m):
    o.data.materials.clear(); o.data.materials.append(m)


def orig_tex(o, key='diffuseTexture'):
    for n in o.active_material.node_tree.nodes:
        if n.type == 'TEX_IMAGE' and n.image and key.lower() in n.name.lower():
            return n.image
    return None


def recolor(img, target, out, contrast=1.0, keep_alpha=True, gamma=1.0, pct=50):
    """map an image's luminance onto a target colour (sRGB 0-255), preserving texture detail"""
    a = np.array(img.pixels[:], np.float32).reshape(img.size[1], img.size[0], 4)[::-1]
    rgb = a[..., :3]; L = rgb @ np.array([0.299, 0.587, 0.114])
    med = np.percentile(L[a[..., 3] > 0.5] if (a[..., 3] > 0.5).any() else L, pct)
    rel = np.clip((L / max(med, 1e-3)) ** contrast, 0, 3) ** gamma
    col = np.clip(np.array(target) / 255.0 * rel[..., None], 0, 1)
    o = np.concatenate([col, a[..., 3:4] if keep_alpha else np.ones_like(a[..., 3:4])], -1)
    Image.fromarray((o * 255).astype(np.uint8), 'RGBA').save(out)
    return load(out)


def normal_of(o):
    for n in o.active_material.node_tree.nodes:
        if n.type == 'TEX_IMAGE' and n.image and 'normal' in n.name.lower():
            n.image.colorspace_settings.name = 'Non-Color'; return n.image
    return None


# ------------------------------------------------------------------ skin
skin = pbr('Skin_PBR', load(f'{TEX}/skin_albedo_4k.jpg'), load(f'{TEX}/skin_normal_4k.png', True), 0.35,
           load(f'{TEX}/skin_roughness_4k.png', True), sss=0.18)
set_mat(H, skin)

# eyes, teeth, tongue, brows, lashes
e = OBJ['high-poly']
EYETEX = bpy.data.images.load(MPFB_DATA + '/eyes/materials/brown_eye.png')
ea = np.array(EYETEX.pixels[:], np.float32).reshape(EYETEX.size[1], EYETEX.size[0], 4)
e.data.materials.clear()
e.data.materials.append(pbr('Eyes', EYETEX, rough=0.3, sss=0.05))
e.data.materials.append(pbr('Cornea', color=(1, 1, 1), rough=0.02, alpha=0.06))
euv = e.data.uv_layers.active.data; ncor = 0
for p in e.data.polygons:
    u = sum(euv[i].uv[0] for i in p.loop_indices) / p.loop_total; v = sum(euv[i].uv[1] for i in p.loop_indices) / p.loop_total
    px = ea[min(EYETEX.size[1] - 1, int(v * EYETEX.size[1])), min(EYETEX.size[0] - 1, int(u * EYETEX.size[0]))]
    p.material_index = 1 if px[3] < 0.5 else 0; ncor += p.material_index
print('cornea faces', ncor, 'of', len(e.data.polygons))
for k in ('teeth_base', 'tongue01'):
    o = OBJ[k]; set_mat(o, pbr(k.title(), orig_tex(o), rough=0.25 if 'teeth' in k else 0.35, sss=0.1))
for k, col in (('eyebrow009', (14, 10, 9)), ('eyelashes01', (8, 7, 7))):
    o = OBJ[k]; t = orig_tex(o)
    set_mat(o, pbr(k.title(), recolor(t, col, f'{TEX}/{k}_black.png', contrast=0.6), rough=0.5, alpha_mask=True))

# clothes: navy tactical shirt, navy cargo pants, black webbing vest, black fingerless gloves, brown boots
CLOTH = {
    'elvs_male_shirt_untucked_bd1': ((30, 36, 58), 0.85, 0.85),
    'cortu_cargo_pants': ((32, 36, 52), 0.88, 0.9),
    'mindfront_tactical_vest_male': ((34, 36, 34), 0.75, 1.0),
    'learning_mma_fighting_gloves': ((22, 22, 24), 0.55, 0.8),
    'toigo_ankle_boots_male': ((74, 62, 44), 0.6, 1.0),
}
for k, (col, rough, con) in CLOTH.items():
    o = OBJ[k]; t = orig_tex(o); nrm = normal_of(o)
    set_mat(o, pbr(k, recolor(t, col, f'{TEX}/{k}_recol.png', contrast=con, pct=92 if 'boots' in k else 50), nrm, 1.0, rough=rough))

# glasses: split lens faces (transparent texels) from the frame
g = OBJ['kwnet_at_optical_glasses']; gt = orig_tex(g)
ga = np.array(gt.pixels[:], np.float32).reshape(gt.size[1], gt.size[0], 4)
uvl = g.data.uv_layers.active.data
g.data.materials.clear()
g.data.materials.append(pbr('Glasses_Frame', color=(0.16, 0.16, 0.17), rough=0.25, metal=1.0))
g.data.materials.append(pbr('Glasses_Lens', color=(1, 1, 1), rough=0.02, trans=1.0))
lens_faces = 0
for p in g.data.polygons:
    u = sum(uvl[i].uv[0] for i in p.loop_indices) / p.loop_total; v = sum(uvl[i].uv[1] for i in p.loop_indices) / p.loop_total
    px = ga[min(gt.size[1] - 1, int(v * gt.size[1])) % gt.size[1], min(gt.size[0] - 1, int(u * gt.size[0])) % gt.size[0]]
    p.material_index = 1 if px[3] < 0.9 else 0; lens_faces += p.material_index
print('lens faces', lens_faces, 'of', len(g.data.polygons))

# ------------------------------------------------------------------ geometry access (evaluated rest pose, all verts)
for m in H.modifiers:
    if m.type in ('MASK', 'ARMATURE'): m.show_viewport = False
dg = bpy.context.evaluated_depsgraph_get()
me = H.evaluated_get(dg).to_mesh(); me.calc_loop_triangles()
HV = np.array([v.co[:] for v in me.vertices]); HN = np.array([v.normal[:] for v in me.vertices])
LT = np.array([t.vertices[:] for t in me.loop_triangles]); LTL = np.array([t.loops[:] for t in me.loop_triangles])
UV = np.zeros((len(me.loops), 2)); me.uv_layers.active.data.foreach_get('uv', UV.ravel())
body_grp = H.vertex_groups['body'].index
in_body = np.zeros(len(HV), bool)
for v in H.data.vertices:
    if any(g_.group == body_grp for g_ in v.groups): in_body[v.index] = True
for m in H.modifiers:
    if m.type in ('MASK', 'ARMATURE'): m.show_viewport = True
tri_ok = in_body[LT].all(1)
LT, LTL = LT[tri_ok], LTL[tri_ok]
BVH = BVHTree.FromPolygons([tuple(v) for v in HV], [tuple(t) for t in LT])
KD = KDTree(len(HV))
for i, v in enumerate(HV):
    if in_body[i]: KD.insert(v, i)
KD.balance()
VG = {g_.index: g_.name for g_ in H.vertex_groups}
DEFORM = {b.name for b in RIG.data.bones if b.use_deform}
WEI = [None] * len(HV)
for v in H.data.vertices:
    WEI[v.index] = {VG[g_.group]: g_.weight for g_ in v.groups if VG[g_.group] in DEFORM and g_.weight > 0.01}

eL = Vector(RIG.data.bones['eye.L'].head_local); eR = Vector(RIG.data.bones['eye.R'].head_local)
EC = (eL + eR) / 2


def local(P):  # -> hx (char-left +), hy (front +), hz (up)
    return P[:, 0] - EC.x, -(P[:, 1] - EC.y), P[:, 2] - EC.z


A_, B_, C_ = HV[LT[:, 0]], HV[LT[:, 1]], HV[LT[:, 2]]
CEN = (A_ + B_ + C_) / 3
AREA = 0.5 * np.linalg.norm(np.cross(B_ - A_, C_ - A_), axis=1)


def sample(mask, n):
    pr = AREA * mask; pr = pr / pr.sum(); t = rng.choice(len(LT), n, p=pr)
    r1 = np.sqrt(rng.random(n)); r2 = rng.random(n)
    w = np.stack([1 - r1, r1 * (1 - r2), r1 * r2], 1)
    P = w[:, 0:1] * A_[t] + w[:, 1:2] * B_[t] + w[:, 2:3] * C_[t]
    Nn = np.cross(B_[t] - A_[t], C_[t] - A_[t]); Nn /= np.linalg.norm(Nn, axis=1, keepdims=True)
    uv = w[:, 0:1] * UV[LTL[t, 0]] + w[:, 1:2] * UV[LTL[t, 1]] + w[:, 2:3] * UV[LTL[t, 2]]
    return P, Nn, uv


def nz(v): return v / np.linalg.norm(v, axis=-1, keepdims=True)


def tangent(Nn, d):
    d = np.broadcast_to(d, Nn.shape).astype(float); return nz(d - Nn * np.sum(d * Nn, 1, keepdims=True))


def push_out(P, off):
    for i in range(len(P)):
        loc, nrm, _, _ = BVH.find_nearest(Vector(P[i]))
        if loc is None: continue
        d = Vector(P[i]) - loc
        if d.dot(nrm) < off: P[i] = np.array(loc + nrm * off)
    return P


def ribbons(P, Nn, L, lift, comb, S, width, jitter, clump=None, collide=None):
    n = len(P); cur = P + Nn * 0.0004; pts = [cur.copy()]
    jit = rng.normal(0, 1, (n, 3)) * jitter
    for i in range(S):
        t = (i + 0.5) / S
        d = nz(Nn * (lift[:, None] * (1 - t) ** 2) + comb * (1 - (1 - t) ** 2) + jit * t)
        cur = cur + d * (L / S)[:, None]
        if collide is not None: cur = push_out(cur, collide * (1 + i * 0.35))
        pts.append(cur.copy())
    pts = np.stack(pts, 1)
    if clump is not None:
        tt = np.linspace(0, 1, S + 1)[None, :, None]; gd = pts[clump]
        pts = pts + (gd - gd[:, :1] + pts[:, :1] - pts) * 0.6 * tt + (gd - pts) * 0.25 * tt ** 1.5
    tang = np.gradient(pts, axis=1); side = nz(np.cross(tang, Nn[:, None, :]))
    w = (width[:, None] * (1 - 0.6 * np.linspace(0, 1, S + 1))[None, :])[..., None]
    V = np.stack([pts - side * w / 2, pts + side * w / 2], 2).reshape(n, (S + 1) * 2, 3)
    base = (np.arange(n) * (S + 1) * 2)[:, None]; k = np.arange(S)[None, :]
    F = np.stack([base + 2 * k, base + 2 * k + 1, base + 2 * k + 3, base + 2 * k + 2], -1).reshape(-1, 4)
    u0 = rng.integers(0, 4, n) / 4.0
    uu = np.stack([u0, u0 + 0.25], 1)[:, None, :].repeat(S + 1, 1)
    vv = np.linspace(0.0, 1.0, S + 1)[None, :, None].repeat(n, 0).repeat(2, 2)
    UVr = np.stack([uu, vv], -1).reshape(-1, 2)
    NR = np.repeat(Nn, (S + 1) * 2, 0) * 0.5 + nz(V.reshape(-1, 3) - np.array([EC.x, EC.y + 0.03, EC.z - 0.01])) * 0.5
    return V.reshape(-1, 3), F, UVr, nz(NR)


def mesh_from(name, V, F, UVr=None, NR=None, mat=None):
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(V)); me.vertices.foreach_set('co', V.astype(np.float32).ravel())
    me.loops.add(F.size); me.loops.foreach_set('vertex_index', F.astype(np.int32).ravel())
    me.polygons.add(len(F)); me.polygons.foreach_set('loop_start', (np.arange(len(F)) * F.shape[1]).astype(np.int32))
    me.update(calc_edges=True); me.polygons.foreach_set('use_smooth', np.ones(len(F), bool))
    if UVr is not None:
        l = me.uv_layers.new(name='UVMap'); vi = np.zeros(len(me.loops), np.int32); me.loops.foreach_get('vertex_index', vi)
        l.data.foreach_set('uv', UVr[vi].astype(np.float32).ravel())
    if NR is not None: me.normals_split_custom_set_from_vertices([tuple(x) for x in NR])
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
    if mat: o.data.materials.append(mat)
    return o


def skin_like_body(o):
    groups = {}
    for v in o.data.vertices:
        _, i, _ = KD.find(v.co)
        for gname, w in WEI[i].items():
            vg = groups.get(gname) or o.vertex_groups.new(name=gname); groups[gname] = vg
            vg.add([v.index], w, 'REPLACE')
    m = o.modifiers.new('Armature', 'ARMATURE'); m.object = RIG; o.parent = RIG


# ------------------------------------------------------------------ hair-card texture (strands with alpha)
HT = 1024
img = np.zeros((HT, HT, 4), np.float32)
yy = np.arange(HT)[:, None] / HT
for s in range(340):
    x = rng.uniform(0, HT); wpx = rng.uniform(1.2, 3.2); end = rng.uniform(0.70, 1.0)
    wav = rng.uniform(0, 6) * np.sin(yy[:, 0] * rng.uniform(4, 11) + rng.uniform(0, 6))
    xs = np.arange(HT)[None, :]
    taper = np.clip((end - yy[:, 0]) / 0.18, 0, 1)
    a = np.clip(1 - np.abs(xs - (x + wav[:, None])) / (wpx * (0.35 + 0.65 * taper[:, None])), 0, 1) * taper[:, None]
    c = np.array([0.050, 0.038, 0.032]) * rng.uniform(0.6, 1.5)
    img[..., :3] = img[..., :3] * (1 - a[..., None]) + c * a[..., None] * (0.75 + 0.5 * yy[..., None])
    img[..., 3] = np.maximum(img[..., 3], a)
img[..., :3] = np.where(img[..., 3:4] > 0, img[..., :3] / np.maximum(img[..., 3:4], 1e-3) * np.minimum(img[..., 3:4] * 3, 1), 0.03)
Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8)[::-1], 'RGBA').save(f'{TEX}/hair_cards.png')
hair_mat = pbr('Hair_Cards', load(f'{TEX}/hair_cards.png'), rough=0.62, alpha_mask=True)
hair_mat.node_tree.nodes['Principled BSDF'].inputs['Specular IOR Level'].default_value = 0.06
strand_mat = pbr('Stubble', color=(0.022, 0.017, 0.015), rough=0.45)

# ------------------------------------------------------------------ scalp + pompadour
hx, hy, hz = local(CEN)
az = np.arctan2(hx, hy)
HL_A = [0, 0.6, 1.0, 1.25, 1.42, 1.55, 1.9, 2.3, math.pi]
HL_Z = [0.072, 0.064, 0.050, 0.035, -0.025, 0.030, 0.025, -0.045, -0.060]
hl = np.interp(np.abs(az), HL_A, HL_Z)
headm = (CEN[:, 2] > EC.z - 0.2) & (np.abs(hx) < 0.11)
ear = (np.abs(hx) > 0.066) & (hz < 0.03) & (np.abs(az) > 1.4) & (np.abs(az) < 1.95)
GRP = {nm: np.zeros(len(HV)) for nm in ('scalp', 'ears')}
for v in H.data.vertices:
    for g_ in v.groups:
        nm = VG[g_.group]
        if nm in GRP: GRP[nm][v.index] = g_.weight
scalp = headm & (GRP['scalp'][LT].min(1) > 0.3) & (GRP['ears'][LT].max(1) < 0.01)
top_w = np.clip((0.072 - np.abs(hx)) / 0.012, 0, 1) * np.clip((hz - 0.0) / 0.03, 0, 1)

# long top (pompadour) cards
P, Nn, _ = sample(scalp * (top_w > 0.2), 6500)
px, py, pz = local(P)
tw = np.clip((0.072 - np.abs(px)) / 0.012, 0, 1) * np.clip((pz - 0.0) / 0.03, 0, 1)
front = np.clip((py - 0.02) / 0.07, 0, 1)
n = len(P)
L = (0.052 + 0.048 * front + 0.010 * rng.random(n)) * (0.55 + 0.45 * tw)
lift = 0.45 + 1.5 * front
comb = tangent(Nn, np.array([0, 1.0, 0.25])) + np.c_[np.sign(px) * 0.12, np.zeros(n), np.zeros(n)]
cl = rng.choice(n, 260, replace=False); kd = KDTree(len(cl))
for i, c in enumerate(cl): kd.insert(P[c], i)
kd.balance(); ci = np.array([cl[kd.find(p)[1]] for p in P])
V1, F1, U1, N1 = ribbons(P, Nn, L, lift, nz(comb), 8, np.full(n, 0.0070) * (0.7 + 0.6 * rng.random(n)), 0.05,
                         clump=ci, collide=0.0017)
# short fade cards (sides/back)
P, Nn, _ = sample(scalp * (top_w < 0.7), 16000)
px, py, pz = local(P); n = len(P)
hgt = np.clip((pz + 0.05) / 0.11, 0, 1)
L = 0.002 + 0.016 * hgt ** 1.6 + 0.002 * rng.random(n)
comb = tangent(Nn, np.array([0, 0.6, -1.0]))
V2, F2, U2, N2 = ribbons(P, Nn, L, np.full(n, 0.12), comb, 2, np.full(n, 0.0022), 0.25)
# dense hairline cards: cover the root band at the front/temples, sweeping up and back into the pompadour
fw = (scalp * (top_w > 0.2) * ((hz - hl) < 0.03) * (hy > -0.05)).astype(float); print('hairline tris', int(fw.sum()))
P, Nn, _ = sample(fw, 3000)
px, py, pz = local(P); n = len(P)
L = 0.022 + 0.014 * rng.random(n)
comb = tangent(Nn, np.array([0, 0.55, 1.0])) + np.c_[np.sign(px) * 0.10, np.zeros(n), np.zeros(n)]
V3, F3, U3, N3 = ribbons(P, Nn, L, np.full(n, 0.55), nz(comb), 4, np.full(n, 0.0030) * (0.7 + 0.6 * rng.random(n)), 0.10)
V = np.concatenate([V1, V2, V3]); F = np.concatenate([F1, F2 + len(V1), F3 + len(V1) + len(V2)])
hair = mesh_from('Hair_Pompadour', V, F, np.concatenate([U1, U2, U3]), np.concatenate([N1, N2, N3]), hair_mat)
bpy.context.view_layer.update()
mw = hair.matrix_world.copy(); hair.parent = RIG; hair.parent_type = 'BONE'; hair.parent_bone = 'head'
bpy.context.view_layer.update(); hair.matrix_world = mw
print('hair verts', len(V))

# ------------------------------------------------------------------ beard / moustache stubble strands
dens = np.load(f'{TEX}/beard_density.npy').astype(np.float32)
DS = dens.shape[0]
P, Nn, uv = sample(headm & (hz < -0.02) & (hy > -0.07), 120000)
dv = dens[np.clip(((1 - uv[:, 1]) * DS).astype(int), 0, DS - 1), np.clip((uv[:, 0] * DS).astype(int), 0, DS - 1)]
px0, py0, pz0 = local(P)
mz = (pz0 > -0.068) & (pz0 < -0.038) & (np.abs(px0) < 0.034)
keep = rng.random(len(P)) < dv * np.where(mz, 0.9, 0.38)
P, Nn, dv = P[keep], Nn[keep], dv[keep]
px, py, pz = local(P); n = len(P)
must = (pz > -0.068) & (pz < -0.038) & (np.abs(px) < 0.034)
L = np.where(must, 0.0045, 0.0022) * (0.6 + 0.8 * rng.random(n))
comb = tangent(Nn, np.array([0, 0, -1.0])) + np.c_[np.sign(px) * np.where(must, 0.5, 0.15), np.zeros(n), np.zeros(n)]
bv, bf, bu, bn = ribbons(P, Nn, L, np.full(n, 0.5), nz(comb), 2, np.full(n, 0.00022), 0.35)
beard = mesh_from('Beard_Stubble', bv, bf, bu, bn, strand_mat)
skin_like_body(beard)
print('beard strands', n)

# hide body under the cargo pants (the asset has no delete group): hips/legs above the boots
vgp = H.vertex_groups.new(name='Delete.cortu_cargo_pants')
legs = [n for n in VG.values() if n.startswith(('upperleg', 'lowerleg', 'pelvis'))]
for v in H.data.vertices:
    w = sum(g_.weight for g_ in v.groups if VG.get(g_.group) in legs)
    if w > 0.5 and HV[v.index][2] > 0.22 and HV[v.index][2] < 0.93: vgp.add([v.index], 1.0, 'REPLACE')
mk = H.modifiers.new('Hide under pants', 'MASK'); mk.vertex_group = vgp.name; mk.invert_vertex_group = True
# keep the armature modifier first so masks act on the deformed mesh
while H.modifiers[0].type != 'ARMATURE':
    bpy.ops.object.modifier_move_up({'object': H}, modifier=H.modifiers[0].name) if False else H.modifiers.move(H.modifiers.find('Armature') if 'Armature' in H.modifiers else 0, 0)
    break

# tuck the cargo pants into the boots: shrink-wrap pant-leg verts below the boot collar onto the calf
TUCK = False
bo = OBJ['toigo_ankle_boots_male']; pa = OBJ['cortu_cargo_pants']
bz = np.array([(bo.matrix_world @ v.co).z for v in bo.data.vertices])
BT = float(np.percentile(bz, 97)); print('boot top', BT)
mw = pa.matrix_world; mwi = mw.inverted(); nt_ = 0
for v in (pa.data.vertices if TUCK else []):
    P = mw @ v.co
    if P.z > BT + 0.05: continue
    co, idx, d = KD.find(P)
    tgt = Vector(HV[idx]) + Vector(HN[idx]) * 0.004
    f = 1.0 if P.z < BT - 0.02 else (BT + 0.05 - P.z) / 0.07
    v.co = mwi @ P.lerp(tgt, f); nt_ += 1
print('pants verts tucked', nt_)

bpy.ops.wm.save_as_mainfile(filepath=OUT)
print('saved', OUT)
