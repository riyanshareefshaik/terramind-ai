# Rigged, animated avatar (GLB)

`avatar.glb` is a single 27 MB glTF 2.0 binary with embedded textures, a full skeleton and 14 animation clips. It loads in three.js, Babylon.js, Blender, Unity (glTFast) and Unreal (glTF importer).

![animations](preview_animations.png)

## What's in it

| Part | Details |
|---|---|
| Head | Sculpted mesh with the reference portrait projected onto the face, plus a tiling skin-pore normal map |
| Eyes | Separate eyeballs (iris, pupil and limbal ring texture, clear-coat cornea) on `eye.L` / `eye.R` bones for gaze |
| Eyelids | Bone-driven lids (`lid.L` / `lid.R`) for blinking, plus 3D lashes |
| Hair | About 48k individual strand ribbons: swept-back pompadour on top, short skin fade on the sides and back |
| Facial hair | Moustache and stubble strands placed where the photo shows hair; they follow the jaw |
| Glasses | Metal rims, black temples, nose pads and transmissive lenses |
| Outfit | Tactical shirt with rolled sleeves, chest harness and radio, duty belt with pouches, right-thigh holster rig, cargo pants with knee pads, fingerless gloves, boots |
| Rig | 58 bones: spine chain, neck, head, jaw, eyes, lids, arms, 5 two-joint fingers per hand, legs, feet and toes |

## Animations

`Idle`, `Walk`, `Run`, `Wave`, `Talk` (jaw and hand gestures), `Nod_Yes`, `Shake_No`, `Look_Around`, `Blink`, `Thinking`, `Clap`, `Jump`, `Bow`, `Point`.

Walk and Run play in place (no root motion). Idle, Walk, Run and Talk loop seamlessly.

## Viewing

Serve this folder over HTTP and open `viewer.html` (it loads three.js from a CDN):

```bash
cd assets/avatar && python3 -m http.server 8000
```

Then open http://localhost:8000/viewer.html. You can also drag `avatar.glb` into https://gltf-viewer.donmccurdy.com/.

## Rebuilding

`pipeline/` holds the generator. It runs Blender 5.3 as a Python module (`pip install bpy`), plus numpy and Pillow:

1. `textures.py`: makes the skin, pore, fabric, eye, scalp and hair textures, and the face atlas built from the eye-levelled portrait crop (`face_lvl.png`, which is not committed).
2. `build.py`: builds the geometry, materials, rig and weights, and writes `avatar.blend`.
3. `anim_export.py`: keyframes the animation library and exports the GLB.
4. `render.py`: renders Cycles preview shots.

## Limitations

This is a procedural reconstruction from one photo and one turnaround sheet, not a 3D scan. The face likeness comes from the projected photo on a generic sculpted head; the far side of the face is a mirror of the visible side. Skin pores come from a normal map, not geometry. Hair is strand geometry, not a groom simulation. A true photoreal digital double needs multi-view photogrammetry or a dedicated scanning service.
