r"""Per-material UV density (UV units per metre) of every mesh in a .blend -- the input for
od_material_recipe.py fabric_detail / sequin ("uv_density" + "period" -> detail-normal tiling).
Density = sqrt(total UV area / total world-space area) per material; objects are taken as they are in the file.
Usage: blender -b <file.blend> --python od_uv_density.py
Prints one line: UVD {"<material>": {"uv_density": .., "area_m2": .., "faces": .., "objects": [...]}, ...}
(typical Koikatsu atlases: 0.55 - 1.05)"""
import sys as _kk_sys, os as _kk_os  # kkport: path arguments -> absolute (Blender resolves relative render/export paths against C:\)
if '--' in _kk_sys.argv:
    _kk_i = _kk_sys.argv.index('--')
    _kk_sys.argv[_kk_i + 1:] = [_kk_os.path.abspath(x) if not x.startswith('-') and ('/' in x or '\\' in x or _kk_os.path.exists(x) or _kk_os.path.splitext(x)[1].lower() in ('.blend', '.fbx', '.mod3', '.mrl3', '.ctc', '.ccl', '.json', '.png', '.zip', '.tex', '.dds', '.txt')) else x for x in _kk_sys.argv[_kk_i + 1:]]
import bpy, math, json
res = {}
for ob in bpy.data.objects:
    if ob.type != 'MESH' or not ob.data.uv_layers: continue
    me = ob.data; uvl = me.uv_layers.active.data; mw = ob.matrix_world
    for p in me.polygons:
        mat = ob.material_slots[p.material_index].material.name if ob.material_slots and ob.material_slots[p.material_index].material else '?'
        vs = [mw @ me.vertices[i].co for i in p.vertices]; us = [uvl[li].uv for li in p.loop_indices]
        a3 = auv = 0.0
        for k in range(1, len(vs) - 1):
            a3 += (vs[k] - vs[0]).cross(vs[k + 1] - vs[0]).length / 2
            e1, e2 = us[k] - us[0], us[k + 1] - us[0]
            auv += abs(e1.x * e2.y - e1.y * e2.x) / 2
        r = res.setdefault(mat, [0.0, 0.0, 0, set()]); r[0] += a3; r[1] += auv; r[2] += 1; r[3].add(ob.name)
out = {m: {'uv_density': math.sqrt(v[1] / v[0]) if v[0] else 0, 'area_m2': v[0], 'faces': v[2], 'objects': sorted(v[3])} for m, v in res.items()}
print('UVD', json.dumps(out, ensure_ascii=False))
