"""Stage 3: animation library on the MakeHuman default rig (aim-based solver) + GLB export."""
import sys, math, os
import bpy
from mathutils import Euler, Quaternion, Vector, Matrix
from PIL import Image

D = sys.argv[-2]; OUT = sys.argv[-1]
bpy.ops.wm.open_mainfile(filepath=f'{D}/stage2.blend')
sc = bpy.context.scene; sc.render.fps = 30
rig = bpy.data.objects['Human.rig']; rig.name = 'Avatar'
B = rig.data.bones
R0 = {b.name: b.matrix_local.to_3x3().to_quaternion() for b in B}
DIR = {b.name: (b.tail_local - b.head_local).normalized() for b in B}
XAX = {b.name: b.matrix_local.to_3x3().col[0].normalized() for b in B}
PARENT = {b.name: (b.parent.name if b.parent else None) for b in B}
ORDER = [b.name for b in B]                      # bones are stored parents-first
I = Quaternion()


def E(x=0.0, y=0.0, z=0.0): return Euler((math.radians(x), math.radians(y), math.radians(z)), 'XYZ').to_quaternion()
def Rx(a): return E(x=a)
def Ry(a): return E(y=a)
def Rz(a): return E(z=a)
def AX(axis, a): return Quaternion(Vector(axis).normalized(), math.radians(a))
def V(*a): return Vector(a).normalized()
SG = {'L': 1, 'R': -1, 1: 1, -1: -1}
def mx(v, s): return Vector((v.x * SG[s], v.y, v.z))                      # mirror a direction for side s (+1 L, -1 R)
def mq(q, s): return q if SG[s] > 0 else Quaternion((q.w, q.x, -q.y, -q.z))
def ss(a, b, x):
    t = min(1.0, max(0.0, (x - a) / (b - a))); return t * t * (3 - 2 * t)
def S(f, t, T, ph=0.0): return math.sin(2 * math.pi * f * t / T + ph)
def keys(tk, t):
    for (t0, v0), (t1, v1) in zip(tk, tk[1:]):
        if t0 <= t <= t1:
            u = (t - t0) / (t1 - t0) if t1 > t0 else 1; u = 0.5 - 0.5 * math.cos(math.pi * u); return v0 + (v1 - v0) * u
    return tk[-1][1]


class Pose:
    def __init__(self):
        self.abs, self.rel, self.loc, self._D = {}, {}, Vector(), {}

    def D(self, b):                                # absolute (armature-space) delta rotation of bone b
        if b is None: return I
        if b not in self._D:
            p = self.D(PARENT[b])
            self._D[b] = self.abs[b] if b in self.abs else (p @ self.rel[b] if b in self.rel else p)
        return self._D[b]

    def set_rel(self, b, q): self.rel[b] = q @ self.rel.get(b, I); self._D.clear()
    def set_abs(self, b, q): self.abs[b] = q; self._D.clear()

    def aim(self, b, target, twist=0.0, frame=None):
        """point bone b along target (in the rest frame of `frame` bone's current delta, or world)"""
        f = self.D(frame) if frame else I
        t = (f @ Vector(target)).normalized()
        cur = self.D(PARENT[b]) @ DIR[b]       # where the bone would point if it just followed its parent
        q = DIR[b].rotation_difference(t)
        self.set_abs(b, Quaternion(t, math.radians(twist)) @ q)

    def local(self, b):
        Dp = self.D(PARENT[b]); Db = self.D(b)
        Q = Dp.inverted() @ Db
        return R0[b].inverted() @ Q @ R0[b]


SIDES = (('L', 1), ('R', -1))
FING = [f'finger{i}' for i in range(2, 6)]


def spine(p, x=0.0, y=0.0, z=0.0, parts=('spine05', 'spine04', 'spine03', 'spine02', 'spine01')):
    for b in parts: p.set_rel(b, E(x / len(parts), y / len(parts), z / len(parts)))


def neck(p, x=0.0, y=0.0, z=0.0):
    for b in ('neck01', 'neck02', 'neck03'): p.set_rel(b, E(x * 0.15, y * 0.15, z * 0.15))
    p.set_rel('head', E(x * 0.55, y * 0.55, z * 0.55))


def arm(p, s, up, fore, tw_up=0.0, tw_fore=0.0, hand=None):
    """up/fore: directions for the L arm in the chest frame; mirrored for R"""
    p.aim('shoulder01.' + s, mx(V(*up), s), tw_up * SG[s], frame='spine01')
    p.aim('lowerarm01.' + s, mx(V(*fore), s), tw_fore * SG[s], frame='spine01')
    if hand: p.set_rel('wrist.' + s, mq(E(*hand), s))


def curl(p, s, amt, thumb=None, only=None):
    for f in FING:
        if only and f not in only: continue
        for j, k in (('1', 0.8), ('2', 1.0), ('3', 0.7)):
            b = f'{f}-{j}.{s}'; p.set_rel(b, AX(XAX[b], amt * k))
    th = amt * 0.5 if thumb is None else thumb
    for j in ('2', '3'):
        b = f'finger1-{j}.{s}'; p.set_rel(b, AX(XAX[b], th))


def leg(p, s, thigh, shin, foot=None):
    p.aim('upperleg01.' + s, mx(V(*thigh), s), frame='root')
    p.aim('lowerleg01.' + s, mx(V(*shin), s), frame='root')
    p.set_abs('foot.' + s, foot if foot is not None else p.D('root'))


# relaxed-arm defaults (directions in chest frame: x out, -y forward, z up)
UP_RELAX, FORE_RELAX = (0.17, 0.02, -1.0), (0.10, -0.32, -1.0)
TW_UP, TW_FORE = 0.0, 0.0


def base(arms=True, legs=True):
    p = Pose()
    if legs:
        for s, _ in SIDES: leg(p, s, (0.035, 0.0, -1.0), (0.02, 0.03, -1.0))
    if arms:
        for s, _ in SIDES: arm(p, s, UP_RELAX, FORE_RELAX, TW_UP, TW_FORE); curl(p, s, 12, 8)
    return p


def blink(p, t, times, dur=0.2):
    b = 0.0
    for t0 in times:
        x = (t - t0) / dur
        if 0 < x < 1: b = max(b, math.sin(math.pi * x) ** 0.8)
    for s, _ in SIDES:
        p.set_rel('orbicularis03.' + s, Rx(LID_CLOSE * b)); p.set_rel('orbicularis04.' + s, Rx(-LID_CLOSE * 0.25 * b))


def look(p, yaw, pitch):
    for s, _ in SIDES: p.set_rel('eye.' + s, Rz(yaw) @ Rx(-pitch))


LID_CLOSE = 32.0


# ------------------------------------------------------------------ the animation library
def idle(t, T=4.0):
    p = base(); b = S(1, t, T)
    spine(p, x=0.8 * b, z=1.2 * S(1, t, T, 0.4)); neck(p, x=1.2 * S(2, t, T), z=2.5 * S(1, t, T, 1.0))
    for s, k in SIDES: arm(p, s, (0.17, 0.02 - 0.02 * b, -1.0), FORE_RELAX); curl(p, s, 12, 8)
    blink(p, t, (1.2, 3.15))
    look(p, keys([(0, 0), (0.9, 0), (1.0, 9), (2.1, 9), (2.2, -6), (2.9, -6), (3.0, 0), (4, 0)], t),
         keys([(0, 0), (2.1, 0), (2.2, -3), (2.9, -3), (3.0, 0), (4, 0)], t))
    return p


def locomotion(t, T, thigh, knee, arm_sw, elbow, bob, lean, run=False):
    p = Pose(); ph = 2 * math.pi * t / T
    p.loc = Vector((0, 0, (-0.012 if not run else -0.03) + bob * math.cos(2 * ph)))
    p.set_rel('root', Rz(-6 * math.sin(ph)) @ Rx(lean * 0.3))
    spine(p, x=lean * 0.7, z=9 * math.sin(ph)); neck(p, x=-lean * 0.8, z=-3 * math.sin(ph))
    for s, o in (('L', 0.0), ('R', math.pi)):
        f = ph + o; sw = math.sin(f)
        a = math.radians(thigh * sw); k = math.radians((6 if not run else 20) + knee * max(0.0, math.cos(f)) ** 1.5)
        th = Vector((0.03, -math.sin(a), -math.cos(a)))
        sh = Vector((0.02, -math.sin(a - k), -math.cos(a - k)))
        fp = Rx(-14 * sw - 0.3 * math.degrees(k) + (10 if run else 0))
        leg(p, s, th, sh, p.D('root') @ fp)
        aa = math.radians(arm_sw * sw); el = math.radians(elbow + 12 * max(0.0, -sw))
        up = (0.16, math.sin(aa), -math.cos(aa)); fo = (0.10, math.sin(aa) - math.sin(el) * 1.0, -math.cos(aa) * math.cos(el) + 0.0)
        arm(p, s, up, (0.10, -math.sin(el - aa), -math.cos(el - aa)))
        curl(p, s, 25 if not run else 65, 15)
    blink(p, t, (0.3,))
    return p


def walk(t): return locomotion(t, 32 / 30, 25, 55, 18, 12, 0.018, 3)
def run(t): return locomotion(t, 20 / 30, 42, 100, 38, 85, 0.035, 12, run=True)


def wave(t, T=3.0):
    p = base(); e = ss(0, 0.45, t) * (1 - ss(T - 0.5, T, t))
    w = 22 * S(3, t, T) * e
    up = Vector(UP_RELAX).lerp(Vector((1.0, -0.15, 0.55)), e)
    fo_up = Vector((math.sin(math.radians(w)) * 0.9 + 0.15, -0.25, 1.0))
    fore = Vector(FORE_RELAX).lerp(fo_up, e)
    arm(p, 'R', up, fore, 0, -70 * e); curl(p, 'R', 12 * (1 - e) + 3 * e, 6)
    neck(p, y=-5 * e, z=-6 * e); spine(p, y=-3 * e); look(p, -6 * e, 0); blink(p, t, (2.2,))
    return p


def talk(t, T=4.0):
    p = base(); env = ss(0, 0.3, t) * (1 - ss(T - 0.3, T, t))
    jaw = max(0.0, 5 * S(17, t, T) + 3 * S(29, t, T, 1.3) + 1.5) * env
    p.set_rel('jaw', Rx(jaw * 1.3))
    neck(p, x=3 * S(3, t, T), z=5 * S(1, t, T, 0.5), y=2 * S(2, t, T))
    g = 0.5 + 0.5 * S(2, t, T, -1.2)
    arm(p, 'R', Vector(UP_RELAX).lerp(Vector((0.25, -0.45, -1.0)), env),
        Vector(FORE_RELAX).lerp(Vector((0.15 + 0.2 * g, -1.0, 0.15 * g)), env), 0, -55 * env)
    arm(p, 'L', Vector(UP_RELAX).lerp(Vector((0.2, -0.2, -1.0)), env * 0.6), Vector(FORE_RELAX).lerp(Vector((0.1, -1.0, -0.5)), env * 0.6))
    blink(p, t, (1.5, 3.4)); look(p, 4 * S(1, t, T), 1.5 * S(2, t, T))
    return p


def nod(t, T=2.0):
    p = base(); a = 13 * (0.5 - 0.5 * math.cos(2 * math.pi * 3 * t / T)); neck(p, x=a); blink(p, t, (0.9,)); return p


def shake(t, T=2.0):
    p = base(); a = 24 * S(2.5, t, T) * math.sin(math.pi * t / T); neck(p, z=a); look(p, -a * 0.3, 0); return p


def look_around(t, T=5.0):
    p = base()
    hy = keys([(0, 0), (1.0, 45), (2.0, 45), (2.9, -45), (3.9, -45), (5.0, 0)], t)
    hp = keys([(0, 0), (1.0, -8), (2.0, 6), (2.9, -5), (3.9, 8), (5.0, 0)], t)
    ey = keys([(0, 0), (0.6, 28), (2.0, 12), (2.5, -28), (3.9, -12), (4.5, 0), (5.0, 0)], t)
    spine(p, z=hy * 0.25, parts=('spine02', 'spine01')); neck(p, x=hp, z=hy * 0.75)
    look(p, ey - hy * 0.1, -hp * 0.5); blink(p, t, (0.7, 2.55, 4.4))
    return p


def blink_only(t, T=1.0):
    p = base(); blink(p, t, (0.1, 0.5), 0.18); return p


def think(t, T=4.0):
    p = base(); e = ss(0, 0.7, t) * (1 - ss(T - 0.7, T, t))
    arm(p, 'R', Vector(UP_RELAX).lerp(Vector((0.05, -0.55, -0.8)), e), Vector(FORE_RELAX).lerp(Vector((-0.4, -0.02, 1.0)), e), 0, -40 * e)
    curl(p, 'R', 12 + 45 * e, 10 + 15 * e, only=('finger3', 'finger4', 'finger5'))
    arm(p, 'L', Vector(UP_RELAX).lerp(Vector((0.25, -0.45, -1.0)), e), Vector(FORE_RELAX).lerp(Vector((-0.8, -0.4, 0.25)), e), 0, -30 * e)
    neck(p, y=6 * e, x=5 * e, z=5 * e * S(1, t, T)); look(p, 14 * e, 14 * e); blink(p, t, (2.6,))
    return p


def clap(t, T=2.0):
    p = base(arms=False)
    e = ss(0, 0.35, t) * (1 - ss(T - 0.35, T, t))
    c = 0.5 + 0.5 * math.cos(2 * math.pi * 4 * (t - 0.35) / (T - 0.7)) if 0.35 < t < T - 0.35 else 1.0
    for s, k in SIDES:
        arm(p, s, Vector(UP_RELAX).lerp(Vector((0.25, -0.75, -0.65)), e),
            Vector(FORE_RELAX).lerp(Vector((-0.55 + 0.35 * c, -1.0, 0.25)), e), 0, -80 * e)
        curl(p, s, 10, 5)
    blink(p, t, (1.0,))
    return p


def jump(t, T=1.8):
    p = Pose()
    c = keys([(0, 0), (0.4, 1.0), (0.55, 0.0), (1.05, 0.15), (1.2, 0.7), (1.5, 0.1), (1.8, 0)], t)
    h = 0.0
    if 0.5 < t < 1.12: u = (t - 0.5) / 0.62; h = 0.32 * 4 * u * (1 - u)
    up = keys([(0, 0), (0.4, -0.6), (0.55, 1.0), (0.9, 0.7), (1.15, -0.3), (1.5, 0), (1.8, 0)], t)
    p.loc = Vector((0, 0, -0.21 * c + h))
    spine(p, x=25 * c); neck(p, x=-20 * c)
    a = math.radians(60 * c); k = math.radians(115 * c)
    for s, _ in SIDES:
        leg(p, s, (0.05, -math.sin(a), -math.cos(a)), (0.03, -math.sin(a - k), -math.cos(a - k)))
        ua = math.radians(-35 * max(0.0, -up) + 160 * max(0.0, up))
        arm(p, s, (0.2, -math.sin(ua), -math.cos(ua)), (0.15, -math.sin(ua + 0.3), -math.cos(ua + 0.3)))
        curl(p, s, 30, 15)
    blink(p, t, (1.25,))
    return p


def bow(t, T=2.5):
    p = base(); e = keys([(0, 0), (0.8, 1), (1.5, 1), (2.5, 0)], t)
    p.set_rel('root', Rx(10 * e)); spine(p, x=28 * e); neck(p, x=10 * e)
    for s, _ in SIDES: arm(p, s, UP_RELAX, FORE_RELAX); curl(p, s, 12, 8)
    look(p, 0, -10 * e); blink(p, t, (1.1,))
    return p


def point(t, T=2.5):
    p = base(); e = ss(0, 0.5, t) * (1 - ss(T - 0.5, T, t))
    arm(p, 'R', Vector(UP_RELAX).lerp(Vector((0.25, -1.0, 0.0)), e), Vector(FORE_RELAX).lerp(Vector((0.2, -1.0, 0.05)), e), 0, -60 * e)
    curl(p, 'R', 12 * (1 - e) + 85 * e, 8 + 30 * e, only=('finger3', 'finger4', 'finger5'))
    curl(p, 'R', 12 * (1 - e), 0, only=('finger2',))
    spine(p, z=-8 * e, parts=('spine02', 'spine01')); neck(p, z=-10 * e); look(p, -8 * e, 0); blink(p, t, (1.4,))
    return p


ANIMS = [('Idle', idle, 4.0), ('Walk', walk, 32 / 30), ('Run', run, 20 / 30), ('Wave', wave, 3.0), ('Talk', talk, 4.0),
         ('Nod_Yes', nod, 2.0), ('Shake_No', shake, 2.0), ('Look_Around', look_around, 5.0), ('Blink', blink_only, 1.0),
         ('Thinking', think, 4.0), ('Clap', clap, 2.0), ('Jump', jump, 1.8), ('Bow', bow, 2.5), ('Point', point, 2.5)]

if os.environ.get('POSE_TEST'):
    ANIMS = [a for a in ANIMS if a[0] in os.environ['POSE_TEST'].split(',')]

rig.animation_data_create()
for pb in rig.pose.bones: pb.rotation_mode = 'QUATERNION'
ANIM_BONES = [b for b in ORDER]
for name, fn, T in ANIMS:
    act = bpy.data.actions.new(name); act.use_fake_user = True
    rig.animation_data.action = act
    nf = round(T * 30); prev = {}
    for fr in range(0, nf + 1):
        p = fn(fr / 30.0)
        for bn in ANIM_BONES:
            ql = p.local(bn)
            if bn in prev: ql.make_compatible(prev[bn])
            prev[bn] = ql
            pb = rig.pose.bones[bn]; pb.rotation_quaternion = ql
            pb.keyframe_insert('rotation_quaternion', frame=fr, group=bn)
        rb = rig.pose.bones['root']
        rb.location = R0['root'].to_matrix().inverted() @ p.loc
        rb.keyframe_insert('location', frame=fr, group='root')
    tr = rig.animation_data.nla_tracks.new(); tr.name = name
    tr.strips.new(name, 0, act)
    rig.animation_data.action = None
    print('anim', name, nf)
for pb in rig.pose.bones: pb.rotation_quaternion = I; pb.location = (0, 0, 0)

# shrink very large textures and convert opaque PNGs to JPEG to keep the GLB lean
TMP = f'{D}/tex/export'; os.makedirs(TMP, exist_ok=True)
for img in bpy.data.images:
    if not img.filepath and not img.packed_file: continue
    try:
        src = Image.open(img.filepath_from_user() if not img.packed_file else __import__('io').BytesIO(img.packed_file.data))
    except Exception:
        continue
    has_alpha = src.mode in ('RGBA', 'LA') and src.getchannel('A').getextrema()[0] < 250
    nm = img.name.lower()
    lim = 4096 if ('skin_albedo' in nm or 'skin_normal' in nm) else 1024 if ('teeth' in nm or 'tongue' in nm) else 2048
    im = src.convert('RGBA' if has_alpha else 'RGB')
    if max(im.size) > lim: im = im.resize((lim, lim), Image.LANCZOS)
    ext = 'png' if has_alpha else 'jpg'
    path = f'{TMP}/{os.path.splitext(os.path.basename(img.name))[0]}.{ext}'
    im.save(path, quality=92) if ext == 'jpg' else im.save(path, optimize=True)
    cs = img.colorspace_settings.name
    if img.packed_file: img.unpack(method='REMOVE')
    img.filepath = path; img.reload(); img.colorspace_settings.name = cs; img.pack()
sc.frame_start, sc.frame_end = 0, 120
bpy.ops.wm.save_as_mainfile(filepath=f'{D}/stage3.blend')
bpy.ops.export_scene.gltf(filepath=OUT, export_format='GLB', export_animations=True, export_animation_mode='ACTIONS',
                          export_skins=True, export_morph=False, export_image_format='AUTO', export_yup=True,
                          export_def_bones=False, export_optimize_animation_size=True, export_apply=True)
print('exported', OUT, os.path.getsize(OUT) / 1e6, 'MB')
