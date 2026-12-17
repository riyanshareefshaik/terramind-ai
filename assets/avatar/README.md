# Realistic rigged, animated avatar (GLB)

`avatar.glb` is a 52 MB glTF 2.0 binary with embedded PBR textures, the MakeHuman 163-bone skeleton and 14 animation clips. The body comes from [MakeHuman](http://www.makehumancommunity.org/) via its Blender add-on [MPFB2](https://github.com/makehumancommunity/mpfb2). It loads in three.js, Babylon.js, Blender, Unity (glTFast) and Unreal (glTF importer).

![face](preview_face.png) ![face 3/4](preview_face34.png)

![animations](preview_animations.png)

## What's in it

| Part | Details |
|---|---|
| Body | MakeHuman base mesh (about 19k vertices, realistic topology), shaped with macro settings (male, about 26 years old, athletic, South Asian ethnic mix) and 30-odd face and body targets (oval/square head, chin, cheeks, nose width and nostrils, lips, eye bags, neck, torso) |
| Skin | 4K PBR set in MakeHuman UV space, made by `tex_mh.py`: an albedo recoloured in LAB to a medium-brown tone, with natural lip colour, stubble shadow and a scalp fade under the hair; a pore and follicle normal map; and a roughness map (oilier T-zone, matte stubble). Subsurface scattering is set in the Blender file. glTF has no SSS, so the GLB uses plain PBR |
| Eyes | MakeHuman high-poly eyes with a brown iris and a separate transparent cornea shell; `eye.L` / `eye.R` bones for gaze |
| Eyelids | `orbicularis03/04` bones drive blinks |
| Hair | About 26k alpha-masked hair cards (243k vertices): a swept-up pompadour with clumping, a dense hairline band and a short skin fade on the sides and back |
| Facial hair | About 6k moustache and stubble strands, where the reference photo shows hair. They are skinned to the jaw, so they move when he talks |
| Brows and lashes | MakeHuman `eyebrow009` and `eyelashes01`, recoloured near-black |
| Glasses | Rectangular metal frame (gunmetal, metallic) with transmissive lenses |
| Outfit | Navy shirt, black tactical plate-carrier vest, navy cargo pants with knee panels, black fingerless gloves, brown leather ankle boots. All are MakeHuman proxies fitted and weighted to the body; the body is masked where clothing covers it, so nothing pokes through |
| Rig | MakeHuman `default` rig: 163 bones, including jaw, tongue, eyes, lids, full fingers and toes |

## Animations

`Idle`, `Walk`, `Run`, `Wave`, `Talk` (jaw and hand gestures), `Nod_Yes`, `Shake_No`, `Look_Around`, `Blink`, `Thinking`, `Clap`, `Jump`, `Bow`, `Point`.

Walk and Run play in place (no root motion). Idle, Walk, Run and Talk loop.

## Viewing

Serve this folder over HTTP and open `viewer.html`. It loads three.js from a CDN.

```bash
cd assets/avatar && python3 -m http.server 8000
```

Then open:
- http://localhost:8000/viewer.html for the realistic model
- http://localhost:8000/viewer.html?src=avatar_stylized.glb for the earlier stylised version

## Rebuilding (`pipeline/makehuman/`)

Requirements:
- Blender 5.3 as a Python module (`pip install bpy`), plus numpy and Pillow.
- The MPFB2 add-on, installed as a Blender extension.
- The MakeHuman system assets, plus these asset packs unpacked into MPFB's user data folder: `pants01`, `shoes01`, `gloves01`, `glasses01`, `shirts02` and `equipment03` (from http://www.makehumancommunity.org/).

Steps:

1. `python3 mh_build.py stage1.blend`: builds the human (macros and face targets), skin, rig, eyes, brows, lashes, teeth and tongue, and fits the clothes.
2. `python3 export_geo.py stage1.blend geo.npz`: dumps rest-pose positions, UVs and vertex groups for texturing.
3. `python3 tex_mh.py . tex`: writes the 4K skin albedo, normal and roughness maps. It reads two image files that are not committed: `mh_skin_diffuse.png` (a copy of MakeHuman's `young_lightskinned_male_diffuse.png`) and `face_lvl.png` (an eye-levelled crop of the reference portrait, used only to place the stubble).
4. `python3 mh_assemble.py . stage2.blend`: sets up the PBR materials, cornea, glasses lenses and clothing colours, and adds the hair cards and beard strands.
5. `python3 mh_anim_export.py . avatar.glb`: keyframes the 14 clips with an aim-based pose solver and exports the GLB.
6. `python3 render_mh.py stage3.blend out face,face34,full_34 Idle 10`: Cycles preview renders.

`pipeline/stylized/` is the earlier fully procedural (non-MakeHuman) build that produced `avatar_stylized.glb`.

## Credits and licences

| Asset | Author | Licence |
|---|---|---|
| Base mesh, targets, skins, rig, eyes, brows, lashes, teeth, tongue | MakeHuman team (Data Collection AB, Joel Palmius, Jonas Hauquier) | CC0 |
| Cargo pants (`cortu_cargo_pants`) | Cortu Johnstone | CC0 |
| Ankle boots (`toigo_ankle_boots_male`) | MRT | CC0 |
| Fingerless gloves (`learning_mma_fighting_gloves`) | unknown (MakeHuman `gloves01` pack) | Distributed in a CC0 pack; the file header carries MakeHuman's legacy AGPL3 notice with its exception for exported models |
| Glasses (`kwnet_at_optical_glasses`) | kwnet_at (MakeHuman `glasses01` pack) | Same as the gloves |
| Shirt (`elvs_male_shirt_untucked_bd1`) | **Elvaerwyn** | **CC BY**: attribution required |
| Tactical vest (`mindfront_tactical_vest_male`) | **Mindfront (Sweden)** | **CC BY 4.0**: attribution required |

If you redistribute `avatar.glb`, keep the CC BY attributions above.

## Limitations

- **Not a scan.** This is a MakeHuman character shaped to resemble the reference photo and turnaround, with photographic-style PBR skin. It is not a scanned digital double, and the likeness is approximate.
- **Below AAA quality.** AAA game characters (GTA-class) use photogrammetry scans, hand-sculpted wrinkle maps, strand grooms and custom shaders. This model is a real-time-ready step toward that, not a match for it.
- **Outfit differences.** The outfit uses the closest freely licensed MakeHuman garments. Details from the turnaround sheet with no matching asset (chest radio, duty-belt pouches, thigh holster, rolled sleeves) are not modelled.
- **Hair.** The hair is cards plus strands, not a simulated groom.
