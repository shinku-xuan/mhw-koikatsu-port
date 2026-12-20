"""Look test preview: approximate the MHW PL_Mt look (diffuse = albedo x BaseMapFactor lit by the scene, plus
emission = emissive map x EmissiveMapFactor, alpha cut 0.5) for v3 and the material tests, in a day and a shade scene.
This is only an approximation: the game's exposure, tonemapping, the real content of null_RMT and the snow/CMM blend
are not reproduced. All versions use the same lights and exposure, so they can be compared with each other.
Usage: blender -b <char_B_p5_fixblack.blend> --python p6_render_look_preview.py -- <out_dir> <versions.json>
versions.json: [{"tag", "albedo_dir", "emissive_dir", "emissive_suffix", "skip_suffix": [...], "spec": spec.json | null}]
(the spec is the p6_patch_mrl3_look.py spec; null = v3 values). Writes <out_dir>/<tag>_<scene>_<view>.png."""
import sys as _kk_sys, os as _kk_os  # kkport: path arguments -> absolute (Blender resolves relative render/export paths against C:\)
if '--' in _kk_sys.argv:
    _kk_i = _kk_sys.argv.index('--')
    _kk_sys.argv[_kk_i + 1:] = [_kk_os.path.abspath(x) if not x.startswith('-') and ('/' in x or '\\' in x or _kk_os.path.exists(x) or _kk_os.path.splitext(x)[1].lower() in ('.blend', '.fbx', '.mod3', '.mrl3', '.ctc', '.ccl', '.json', '.png', '.zip', '.tex', '.dds', '.txt')) else x for x in _kk_sys.argv[_kk_i + 1:]]
import bpy, math, sys, json
from pathlib import Path
from mathutils import Vector

a = sys.argv[sys.argv.index('--') + 1:]
out, versions = Path(a[0]).resolve(), json.loads(Path(a[1]).read_text(encoding='utf-8'))
out.mkdir(parents=True, exist_ok=True)
V3 = {'BaseMapFactor': 0.5, 'EmissiveMapFactor': 1.5 * 1.15, 'Metalic': 0.0, 'Roughness': 1.0}  # 1.15 = mean of the AnimEmit 1.0-1.3 pulse

arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE' and o.name.startswith('f_body'))
col = arm.users_collection[0]
for c in list(bpy.context.view_layer.layer_collection.children):
    if c.collection != col and col.name not in [x.name for x in c.collection.children_recursive]:
        c.exclude = True
meshes = [o for o in col.objects if o.type == 'MESH']
imgs = {}


def img(p):
    if p not in imgs:
        imgs[p] = bpy.data.images.load(str(p))
    return imgs[p]


def params(spec, name):
    if spec is None:
        return dict(V3)
    p = dict(V3); p.update(spec.get('default', {})); p.update(spec.get('by_texture', {}).get(name, {}))
    return p


def build(ver):
    spec = json.loads(Path(ver['spec']).read_text(encoding='utf-8')) if ver.get('spec') else None
    for o in meshes:
        name = o.name.split('__', 1)[1].split('.')[0]
        p = params(spec, name)
        suf = '' if name in ver.get('skip_suffix', []) else ver.get('emissive_suffix', '')
        alb_dir = Path(ver['albedo_dir']) if (Path(ver['albedo_dir']) / f'{name}.png').exists() else Path(ver['fallback_dir'])
        em_dir = Path(ver['emissive_dir']) if (Path(ver['emissive_dir']) / f'{name}{suf}.png').exists() else Path(ver['fallback_dir'])
        if not (em_dir / f'{name}{suf}.png').exists():
            suf = ''
        m = bpy.data.materials.new(f"{ver['tag']}_{name}"); m.use_nodes = True; nt = m.node_tree; nt.nodes.clear()
        ta = nt.nodes.new('ShaderNodeTexImage'); ta.image = img(alb_dir / f'{name}.png')
        te = nt.nodes.new('ShaderNodeTexImage'); te.image = img(em_dir / f'{name}{suf}.png')
        mul = nt.nodes.new('ShaderNodeVectorMath'); mul.operation = 'SCALE'; mul.inputs['Scale'].default_value = p['BaseMapFactor']
        bs = nt.nodes.new('ShaderNodeBsdfPrincipled')
        bs.inputs['Metallic'].default_value = p['Metalic']; bs.inputs['Roughness'].default_value = p['Roughness']
        bs.inputs['Emission Strength'].default_value = p['EmissiveMapFactor']
        gt = nt.nodes.new('ShaderNodeMath'); gt.operation = 'GREATER_THAN'; gt.inputs[1].default_value = 0.5
        o_ = nt.nodes.new('ShaderNodeOutputMaterial')
        nt.links.new(ta.outputs['Color'], mul.inputs[0]); nt.links.new(mul.outputs[0], bs.inputs['Base Color'])
        nt.links.new(te.outputs['Color'], bs.inputs['Emission Color'])
        nt.links.new(ta.outputs['Alpha'], gt.inputs[0]); nt.links.new(gt.outputs[0], bs.inputs['Alpha'])
        nt.links.new(bs.outputs[0], o_.inputs[0])
        o.data.materials.clear(); o.data.materials.append(m)


sc = bpy.context.scene
sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'; sc.cycles.samples = 48; sc.cycles.use_denoising = True
sc.cycles.transparent_max_bounces = 32
sc.view_settings.view_transform = 'AgX'; sc.view_settings.look = 'None'; sc.view_settings.exposure = 0.0
w = bpy.data.worlds.new('W'); w.use_nodes = True; sc.world = w
bg = w.node_tree.nodes['Background']
sun = bpy.data.objects.new('sun', bpy.data.lights.new('sun', 'SUN')); sc.collection.objects.link(sun)
sun.data.angle = math.radians(3)
sun.rotation_euler = (math.radians(50), 0, math.radians(35))   # from front-right, above
SCENES = {'day': ((0.62, 0.72, 0.85), 0.9, 4.0), 'shade': ((0.6, 0.66, 0.8), 0.45, 0.0)}

cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam')); sc.collection.objects.link(cam); sc.camera = cam
h = (arm.matrix_world @ arm.data.bones['MhBone_004'].head_local).z
VIEWS = {'body': (Vector((0, 0, (h + 0.12) / 2 - 0.02)), 2.7, 28, (560, 1000)),
         'face': (Vector((0, 0, h + 0.08)), 0.6, 22, (700, 700))}
for ver in versions:
    build(ver)
    for sname, (sky, sky_s, sun_s) in SCENES.items():
        bg.inputs['Color'].default_value = (*sky, 1); bg.inputs['Strength'].default_value = sky_s
        sun.data.energy = sun_s; sun.hide_render = sun_s == 0
        for vname, (target, dist, yaw, res) in VIEWS.items():
            if sname == 'shade' and vname == 'face':
                continue
            cam.data.lens = 50
            ang = math.radians(yaw)
            cam.location = target + Vector((math.sin(ang) * dist, -math.cos(ang) * dist, 0.05 * dist))
            cam.rotation_euler = (target - cam.location).to_track_quat('-Z', 'Y').to_euler()
            sc.render.resolution_x, sc.render.resolution_y = res
            sc.render.filepath = str(out / f"{ver['tag']}_{sname}_{vname}.png")
            bpy.ops.render.render(write_still=True)
            print('P6_RENDER', ver['tag'], sname, vname)
