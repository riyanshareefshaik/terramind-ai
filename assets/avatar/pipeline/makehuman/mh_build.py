"""Stage 1: build the MakeHuman character (body shape, face targets, proxies, clothes, rig) with MPFB2."""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, addon_utils, importlib
bpy.ops.wm.read_factory_settings(use_empty=True)
addon_utils.enable('bl_ext.user_default.mpfb', default_set=True)
P = 'bl_ext.user_default.mpfb.services.'
HS = importlib.import_module(P + 'humanservice').HumanService
TS = importlib.import_module(P + 'targetservice').TargetService
DATA = '/root/.config/blender/5.3/extensions/.user/user_default/mpfb/data'
OUT = sys.argv[-1]

macro = TS.get_default_macro_info_dict()
macro.update(gender=1.0, age=0.44, muscle=0.66, weight=0.55, height=0.63, proportions=0.75)
macro['race'] = {'asian': 0.30, 'caucasian': 0.52, 'african': 0.18}
h = HS.create_human(macro_detail_dict=macro)

# face/body shaping from the reference photo + turnaround (values 0..1 on the named side of each modifier)
FACE = {
    'head/head-oval': 0.45, 'head/head-square': 0.25, 'head/head-scale-vert-incr': 0.05,
    'forehead/forehead-scale-vert-decr': 0.10,
    'chin/chin-width-incr': 0.30, 'chin/chin-prominent-incr': 0.20, 'chin/chin-height-decr': 0.10, 'chin/chin-bones-incr': 0.25,
    'cheek/l-cheek-volume-incr': 0.30, 'cheek/r-cheek-volume-incr': 0.30, 'cheek/l-cheek-bones-incr': 0.15, 'cheek/r-cheek-bones-incr': 0.15,
    'nose/nose-point-width-incr': 0.35, 'nose/nose-nostrils-width-incr': 0.35, 'nose/nose-flaring-incr': 0.25,
    'nose/nose-volume-incr': 0.20, 'nose/nose-scale-horiz-incr': 0.15, 'nose/nose-point-down': 0.10, 'nose/nose-hump-incr': 0.10,
    'mouth/mouth-lowerlip-volume-incr': 0.35, 'mouth/mouth-upperlip-volume-incr': 0.10, 'mouth/mouth-scale-horiz-incr': 0.10,
    'mouth/mouth-lowerlip-height-incr': 0.15, 'mouth/mouth-cupidsbow-incr': 0.15,
    'eyes/l-eye-bag-incr': 0.20, 'eyes/r-eye-bag-incr': 0.20, 'eyes/l-eye-height2-decr': 0.10, 'eyes/r-eye-height2-decr': 0.10,
    'eyes/l-eye-epicanthus-out': 0.20, 'eyes/r-eye-epicanthus-out': 0.20,
    'eyebrows/eyebrows-trans-down': 0.15,
    'neck/neck-scale-horiz-incr': 0.25, 'neck/neck-scale-depth-incr': 0.15,
    'torso/torso-scale-horiz-incr': 0.15, 'torso/measure-shoulder-dist-incr': 0.20, 'torso/torso-muscle-pectoral-incr': 0.25,
}
missing = []
for k, v in FACE.items():
    path = f"{os.path.dirname(TS.target_full_path('head-oval'))}/../{k}.target.gz"
    path = os.path.normpath(path)
    if not os.path.exists(path): missing.append(k); continue
    TS.load_target(h, path, weight=v, name=os.path.basename(k))
print('missing targets', missing)

HS.set_character_skin(f'{DATA}/skins/young_caucasian_male/young_caucasian_male.mhmat', h, skin_type='GAMEENGINE')


def add(rel, typ, mat='MAKESKIN', **kw):
    f = f'{DATA}/{rel}'
    o = HS.add_mhclo_asset(f, h, asset_type=typ, material_type=mat, **kw)
    print('added', typ, rel, o.name, len(o.data.vertices)); return o


rig = HS.add_builtin_rig(h, 'default')
eyes = add('eyes/high-poly/high-poly.mhclo', 'Eyes')
brows = add('eyebrows/eyebrow009/eyebrow009.mhclo', 'Eyebrows')
lashes = add('eyelashes/eyelashes01/eyelashes01.mhclo', 'Eyelashes')
teeth = add('teeth/teeth_base/teeth_base.mhclo', 'Teeth')
tongue = add('tongue/tongue01/tongue01.mhclo', 'Tongue')
hair = None
CL = {}
for n in ['elvs_male_shirt_untucked_bd1', 'cortu_cargo_pants', 'toigo_ankle_boots_male', 'learning_mma_fighting_gloves',
          'mindfront_tactical_vest_male', 'kwnet_at_optical_glasses']:
    d = f'{DATA}/clothes/{n}'
    mh = [x for x in os.listdir(d) if x.endswith('.mhclo')][0]
    try: CL[n] = add(f'clothes/{n}/{mh}', 'Clothes')
    except Exception as e: print('FAIL', n, repr(e))
for o in bpy.data.objects: print(o.name, o.type, [m.type for m in o.modifiers], [m.name for m in getattr(o.data, 'materials', [])])
bpy.ops.wm.save_as_mainfile(filepath=OUT)
