"""Add the animation library to avatar.blend and export the GLB."""
import bpy, math, sys
from mathutils import Euler, Quaternion, Vector

D = sys.argv[-2]; OUT = sys.argv[-1]
bpy.ops.wm.open_mainfile(filepath=f'{D}/avatar.blend')
sc = bpy.context.scene; sc.render.fps = 30
rig = bpy.data.objects['Avatar']
R0 = {b.name: b.matrix_local.to_3x3() for b in rig.data.bones}
BONES = [b.name for b in rig.data.bones if b.name != 'root']
I = Quaternion()
FINGERS = ('index', 'middle', 'ring', 'pinky')


def E(x=0.0, y=0.0, z=0.0): return Euler((math.radians(x), math.radians(y), math.radians(z)), 'XYZ').to_quaternion()
def Rx(a): return E(x=a)
def Ry(a): return E(y=a)
def Rz(a): return E(z=a)
def mir(q): return Quaternion((q.w, q.x, -q.y, -q.z))
def ss(a, b, x):
    t = min(1.0, max(0.0, (x - a) / (b - a))); return t * t * (3 - 2 * t)
def S(f, t, T, ph=0.0): return math.sin(2 * math.pi * f * t / T + ph)


class Pose(dict):
    def add(self, bone, q):                       # extra rotation applied on top of what is there
        self[bone] = q @ self.get(bone, I)
    def both(self, bone, qL):
        self.add(bone + '.L', qL); self.add(bone + '.R', mir(qL))
    def side(self, bone, s, qL):
        self.add(f'{bone}.{s}', qL if s == 'L' else mir(qL))


def arms_down(p, deg=74, s=('L', 'R')):
    for k in s: p.side('upper_arm', k, Ry(deg))


def curl(p, s, amt, thumb=None, only=None):
    for f in FINGERS:
        if only and f not in only: continue
        p.side(f + '1', s, Ry(amt * 0.8)); p.side(f + '2', s, Ry(amt))
    th = amt * 0.4 if thumb is None else thumb
    p.side('thumb1', s, Rz(th * 0.6)); p.side('thumb2', s, Ry(th * 0.5))


def base(arms=True):
    p = Pose(); p.loc = Vector()
    if arms:
        arms_down(p)
        for s in ('L', 'R'):
            p.side('forearm', s, Rz(-12)); curl(p, s, 14, 10)
    return p


def blink(p, t, times, dur=0.2):
    b = 0.0
    for t0 in times:
        x = (t - t0) / dur
        if 0 < x < 1: b = max(b, math.sin(math.pi * x) ** 0.8)
    p.add('lid.L', Rx(70 * b)); p.add('lid.R', Rx(70 * b))


def look(p, yaw, pitch):
    for s in ('L', 'R'): p.add('eye.' + s, Rz(yaw) @ Rx(-pitch))


def keys(t_keys, t):
    """cosine-interpolated piecewise values: t_keys = [(t, value), ...]"""
    for (t0, v0), (t1, v1) in zip(t_keys, t_keys[1:]):
        if t0 <= t <= t1:
            u = (t - t0) / (t1 - t0) if t1 > t0 else 1; u = 0.5 - 0.5 * math.cos(math.pi * u)
            return v0 + (v1 - v0) * u
    return t_keys[-1][1]


# ---------------------------------------------------------------- animations: f(t) -> Pose
def idle(t, T=4.0):
    p = base(); b = S(1, t, T)
    p.add('spine', Rx(0.8 * b)); p.add('chest', Rx(-1.2 * b))
    p.add('hips', Rz(1.2 * S(1, t, T, 0.4)))
    p.add('neck', Rz(2.5 * S(1, t, T, 1.0)) @ Rx(1.2 * S(2, t, T)))
    p.both('upper_arm', Rx(1.5 * b))
    p.both('shoulder', Ry(-1.0 * b))
    blink(p, t, (1.2, 3.15))
    look(p, keys([(0, 0), (0.9, 0), (1.0, 9), (2.1, 9), (2.2, -6), (2.9, -6), (3.0, 0), (4, 0)], t),
         keys([(0, 0), (2.1, 0), (2.2, -3), (2.9, -3), (3.0, 0), (4, 0)], t))
    return p


def locomotion(t, T, thigh, knee0, knee, lean, arm, elbow, bob, run=False):
    p = base(arms=False); ph = 2 * math.pi * t / T
    for s, o in (('L', 0.0), ('R', math.pi)):
        f = ph + o; sw = math.sin(f)
        p.add('thigh.' + s, Rx(-thigh * sw))
        k = knee0 + knee * max(0.0, math.cos(f)) ** 1.5
        p.add('shin.' + s, Rx(k))
        p.add('foot.' + s, Rx(-14 * sw - 0.35 * k + (8 if run else 0)))
        p.add('toe.' + s, Rx(-12 * max(0.0, -sw)))
        p.side('upper_arm', s, Rx(arm * sw) @ Ry(70 if not run else 62))
        p.side('forearm', s, Rz(-(elbow + 12 * max(0.0, -sw))))
        curl(p, s, 25 if not run else 60, 15)
    p.loc = Vector((0, 0, -0.012 * (1 + run) + bob * math.cos(2 * ph)))
    p.add('hips', Rz(-6 * math.sin(ph)) @ Rx(lean * 0.3))
    p.add('spine', Rx(lean * 0.4)); p.add('chest', Rz(9 * math.sin(ph)) @ Rx(lean * 0.3))
    p.add('neck', Rz(-3 * math.sin(ph)) @ Rx(-lean * 0.6))
    blink(p, t, (0.3,))
    return p


def walk(t): return locomotion(t, 32 / 30, 26, 6, 52, 4, 20, 14, 0.018)
def run(t): return locomotion(t, 20 / 30, 42, 18, 95, 14, 38, 80, 0.035, run=True)


def wave(t, T=3.0):
    p = base(); e = ss(0, 0.45, t) * (1 - ss(T - 0.5, T, t))
    for k in list(p):
        if k.endswith('.R') and k.split('.')[0] in ('upper_arm', 'forearm'): del p[k]
    up = Rz(15 * e) @ Ry(-74 + (74 + 62) * e)
    p['upper_arm.R'] = up
    p['forearm.R'] = (Ry((48 + 22 * S(3, t, T)) * e) @ Rz(12 * (1 - e))) @ Rx(-90 * e)
    curl(p, 'R', 14 * (1 - e) + 3 * e, 8)
    p.add('neck', Ry(-5 * e) @ Rz(-6 * e)); p.add('chest', Ry(-3 * e))
    look(p, -6 * e, 0); blink(p, t, (2.2,))
    return p


def talk(t, T=4.0):
    p = base(); env = ss(0, 0.3, t) * (1 - ss(T - 0.3, T, t))
    jaw = max(0.0, 5 * S(17, t, T) + 3 * S(29, t, T, 1.3) + 1.5) * env
    p.add('jaw', Rx(jaw))
    p.add('neck', Rx(3 * S(3, t, T)) @ Rz(5 * S(1, t, T, 0.5)) @ Ry(2 * S(2, t, T)))
    g = 0.5 + 0.5 * S(2, t, T, -1.2)
    del p['upper_arm.R']; del p['forearm.R']
    p['upper_arm.R'] = Rx(-30 * env) @ Ry(-70)
    p['forearm.R'] = Rz(12 + (55 + 25 * g) * env) @ Rx(-60 * env)
    p.add('upper_arm.L', Rx(-10 * env)); p.add('forearm.L', Rz(-25 * env))
    p.add('hand.R', Rz(10 * S(4, t, T)))
    blink(p, t, (1.5, 3.4)); look(p, 4 * S(1, t, T), 1.5 * S(2, t, T))
    return p


def nod(t, T=2.0):
    p = base(); a = 12 * (0.5 - 0.5 * math.cos(2 * math.pi * 3 * t / T))
    p.add('neck', Rx(a * 0.4)); p.add('head', Rx(a * 0.6)); blink(p, t, (0.9,))
    return p


def shake(t, T=2.0):
    p = base(); a = 24 * S(2.5, t, T) * math.sin(math.pi * t / T)
    p.add('neck', Rz(a * 0.4)); p.add('head', Rz(a * 0.6)); look(p, -a * 0.3, 0)
    return p


def look_around(t, T=5.0):
    p = base()
    hy = keys([(0, 0), (1.0, 45), (2.0, 45), (2.9, -45), (3.9, -45), (5.0, 0)], t)
    hp = keys([(0, 0), (1.0, -8), (2.0, 6), (2.9, -5), (3.9, 8), (5.0, 0)], t)
    ey = keys([(0, 0), (0.6, 28), (2.0, 12), (2.5, -28), (3.9, -12), (4.5, 0), (5.0, 0)], t)
    p.add('chest', Rz(hy * 0.25)); p.add('neck', Rz(hy * 0.35) @ Rx(hp * 0.4)); p.add('head', Rz(hy * 0.4) @ Rx(hp * 0.6))
    look(p, ey - hy * 0.1, -hp * 0.5); blink(p, t, (0.7, 2.55, 4.4))
    return p


def blink_only(t, T=1.0):
    p = base(); blink(p, t, (0.1, 0.5), 0.18); return p


def think(t, T=4.0):
    p = base(); e = ss(0, 0.7, t) * (1 - ss(T - 0.7, T, t))
    del p['upper_arm.R']; del p['forearm.R']
    p['upper_arm.R'] = Rz(28 * e) @ Rx(-62 * e) @ Ry(-74 - 6 * e)
    p['forearm.R'] = Rz(12 + 128 * e) @ Rx(-80 * e)
    curl(p, 'R', 50 * e, 20 * e, only=('middle', 'ring', 'pinky'))
    p.add('upper_arm.L', Rz(-20 * e) @ Rx(-12 * e)); p.add('forearm.L', Rz(-70 * e))
    p.add('neck', Ry(6 * e) @ Rx(4 * e) @ Rz(5 * e * S(1, t, T)))
    look(p, 14 * e, 14 * e); blink(p, t, (2.6,))
    return p


def clap(t, T=2.0):
    p = base(arms=False)
    e = ss(0, 0.35, t) * (1 - ss(T - 0.35, T, t))
    c = 0.5 + 0.5 * math.cos(2 * math.pi * 4 * (t - 0.35) / (T - 0.7)) if 0.35 < t < T - 0.35 else 1.0
    for s in ('L', 'R'):
        p.side('upper_arm', s, Rz(-(24 + 14 * c) * e) @ Rx(-48 * e) @ Ry(74))
        p.side('forearm', s, Rz(-(12 + 78 * e)) @ Rx(-25 * e))
        curl(p, s, 10, 5)
    blink(p, t, (1.0,))
    return p


def jump(t, T=1.8):
    p = base(arms=False)
    c = keys([(0, 0), (0.4, 1.0), (0.55, 0.0), (1.05, 0.15), (1.2, 0.7), (1.5, 0.1), (1.8, 0)], t)
    h = 0.0
    if 0.5 < t < 1.12: u = (t - 0.5) / 0.62; h = 0.32 * 4 * u * (1 - u)
    up = keys([(0, 0), (0.4, -0.6), (0.55, 1.0), (0.9, 0.7), (1.15, -0.3), (1.5, 0), (1.8, 0)], t)
    p.loc = Vector((0, 0, -0.2 * c + h))
    p.both('thigh', Rx(-60 * c)); p.both('shin', Rx(105 * c)); p.both('foot', Rx(-45 * c))
    p.add('spine', Rx(18 * c)); p.add('chest', Rx(10 * c)); p.add('neck', Rx(-18 * c))
    for s in ('L', 'R'):
        p.side('upper_arm', s, Rx(-150 * max(0.0, up) + 45 * max(0.0, -up)) @ Ry(74))
        p.side('forearm', s, Rz(-15)); curl(p, s, 30, 15)
    blink(p, t, (1.25,))
    return p


def bow(t, T=2.5):
    p = base(); e = keys([(0, 0), (0.8, 1), (1.5, 1), (2.5, 0)], t)
    p.add('hips', Rx(12 * e)); p.add('spine', Rx(15 * e)); p.add('chest', Rx(12 * e)); p.add('neck', Rx(10 * e))
    p.both('upper_arm', Rx(-8 * e)); look(p, 0, -10 * e); blink(p, t, (1.1,))
    return p


def point(t, T=2.5):
    p = base(); e = ss(0, 0.5, t) * (1 - ss(T - 0.5, T, t))
    del p['upper_arm.R']; del p['forearm.R']
    for f in FINGERS:
        for j in '12': p.pop(f'{f}{j}.R', None)
    p.pop('thumb1.R', None); p.pop('thumb2.R', None)
    p['upper_arm.R'] = Rz(12 * e) @ Rx(-82 * e) @ Ry(-74 + 4 * e)
    p['forearm.R'] = Rz(12 * (1 - e) + 4 * e)
    curl(p, 'R', 14 * (1 - e) + 85 * e, 10 + 35 * e, only=('middle', 'ring', 'pinky'))
    curl(p, 'R', 14 * (1 - e), 0, only=('index',))
    p.add('chest', Rz(-8 * e)); p.add('neck', Rz(-10 * e)); look(p, -8 * e, 0); blink(p, t, (1.4,))
    return p


ANIMS = [('Idle', idle, 4.0), ('Walk', walk, 32 / 30), ('Run', run, 20 / 30), ('Wave', wave, 3.0),
         ('Talk', talk, 4.0), ('Nod_Yes', nod, 2.0), ('Shake_No', shake, 2.0), ('Look_Around', look_around, 5.0),
         ('Blink', blink_only, 1.0), ('Thinking', think, 4.0), ('Clap', clap, 2.0), ('Jump', jump, 1.8),
         ('Bow', bow, 2.5), ('Point', point, 2.5)]

rig.animation_data_create()
for pb in rig.pose.bones: pb.rotation_mode = 'QUATERNION'
for name, fn, T in ANIMS:
    act = bpy.data.actions.new(name); act.use_fake_user = True
    rig.animation_data.action = act
    nf = round(T * 30); prev = {}
    for fr in range(0, nf + 1):
        p = fn(fr / 30.0)
        for bn in BONES:
            pb = rig.pose.bones[bn]; R = R0[bn]
            q = p.get(bn, I)
            ql = (R.inverted() @ q.to_matrix() @ R).to_quaternion()
            if bn in prev: ql.make_compatible(prev[bn])
            prev[bn] = ql
            pb.rotation_quaternion = ql
            pb.keyframe_insert('rotation_quaternion', frame=fr, group=bn)
        hb = rig.pose.bones['hips']
        hb.location = R0['hips'].inverted() @ getattr(p, 'loc', Vector())
        hb.keyframe_insert('location', frame=fr, group='hips')
    tr = rig.animation_data.nla_tracks.new(); tr.name = name
    st = tr.strips.new(name, 0, act)
    rig.animation_data.action = None
    print('anim', name, nf, 'frames')
for pb in rig.pose.bones:
    pb.rotation_quaternion = I; pb.location = (0, 0, 0)
sc.frame_start, sc.frame_end = 0, 120
bpy.ops.wm.save_as_mainfile(filepath=f'{D}/avatar_anim.blend')
bpy.ops.export_scene.gltf(filepath=OUT, export_format='GLB', export_animations=True, export_animation_mode='ACTIONS',
                          export_skins=True, export_morph=False, export_image_format='AUTO', export_yup=True,
                          export_def_bones=False, export_optimize_animation_size=True, export_apply=False)
print('exported', OUT)
