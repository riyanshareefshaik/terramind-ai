import bpy, sys, math
from mathutils import Vector
args = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
blend, out = args[0], args[1]
shots = args[2].split(',')            # e.g. full_front,face,full_34
action = args[3] if len(args) > 3 else ''
frame = int(args[4]) if len(args) > 4 else 0
bpy.ops.wm.open_mainfile(filepath=blend)
sc = bpy.context.scene
sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'; sc.cycles.samples = 64
sc.cycles.use_denoising = True
sc.render.resolution_percentage = 100
sc.world = bpy.data.worlds.new('w'); sc.world.color = (0.08, 0.085, 0.095); sc.view_settings.view_transform = 'Standard'
rig = bpy.data.objects.get('Avatar') or bpy.data.objects.get('Human.rig')
if action:
    act = bpy.data.actions[action]
    rig.animation_data_create(); rig.animation_data.action = act
    if act.slots: rig.animation_data.action_slot = act.slots[0]
    for t in rig.animation_data.nla_tracks: t.mute = True
sc.frame_set(frame)


def light(name, loc, energy, size=1.0, color=(1, 1, 1)):
    l = bpy.data.lights.new(name, 'AREA'); l.energy = energy; l.size = size; l.color = color
    o = bpy.data.objects.new(name, l); sc.collection.objects.link(o); o.location = loc
    d = Vector((0, 0, 1.2)) - Vector(loc); o.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()


light('key', (-1.5, -3, 2.6), 260, 2)
light('fill', (2.5, -2.0, 1.6), 90, 3, (0.9, 0.95, 1))
light('rim', (0.5, 3, 2.5), 90, 2)
cam_d = bpy.data.cameras.new('c'); cam = bpy.data.objects.new('c', cam_d); sc.collection.objects.link(cam); sc.camera = cam
for s in shots:
    if s.startswith('full'):
        ang = {'full_front': 0, 'full_34': 40, 'full_side': 90, 'full_back': 180}[s]
        cam_d.lens = 50; tgt = Vector((0, 0, 0.95)); dist = 5.2; sc.render.resolution_x, sc.render.resolution_y = 500, 900
    else:
        ang = {'face': 0, 'face34': 35, 'faceside': 80, 'faceback': 160, 'eyes': 0}[s]
        cam_d.lens = 85; tgt = Vector((0, -0.08, 1.68)); dist = 0.85 if s != 'eyes' else 0.30; sc.render.resolution_x, sc.render.resolution_y = 700, 800
    a = math.radians(ang)
    cam.location = tgt + Vector((math.sin(a) * dist, -math.cos(a) * dist, 0.05 if s.startswith('full') else 0.02))
    cam.rotation_euler = (tgt - cam.location).to_track_quat('-Z', 'Y').to_euler()
    sc.render.filepath = f'{out}_{s}.png'
    bpy.ops.render.render(write_still=True)
