"""List non-body KK bones (hair, skirt, accessories) with weights in the KK_fitted_source meshes, as a tree.
Usage: blender -b <p3.blend> --python p4_inspect_kk_chains.py -- <out.json>"""
import sys as _kk_sys, os as _kk_os  # kkport: path arguments -> absolute (Blender resolves relative render/export paths against C:\)
if '--' in _kk_sys.argv:
    _kk_i = _kk_sys.argv.index('--')
    _kk_sys.argv[_kk_i + 1:] = [_kk_os.path.abspath(x) if not x.startswith('-') and ('/' in x or '\\' in x or _kk_os.path.exists(x) or _kk_os.path.splitext(x)[1].lower() in ('.blend', '.fbx', '.mod3', '.mrl3', '.ctc', '.ccl', '.json', '.png', '.zip', '.tex', '.dds', '.txt')) else x for x in _kk_sys.argv[_kk_i + 1:]]
import sys, json
import bpy
out = sys.argv[sys.argv.index('--') + 1]
kk = next(o for o in bpy.data.objects if o.type == 'ARMATURE' and not o.name.startswith('f_body'))
src = bpy.data.collections['KK_fitted_source (KK weights, for physics)']
wsum, vcnt = {}, {}
for o in src.objects:
    if o.type != 'MESH': continue
    gn = {g.index: g.name for g in o.vertex_groups}
    for v in o.data.vertices:
        for g in v.groups:
            if g.weight > 1e-4:
                n = gn[g.group]; wsum[n] = wsum.get(n, 0) + g.weight; vcnt[n] = vcnt.get(n, 0) + 1
BODY = {'Hips','Spine','Chest','Upper Chest','Neck','Head'}
def is_body(n):
    return n in BODY or any(n.startswith(p) for p in ('Left ','Right ')) or any(k in n for k in ('Finger','Thumb'))
res = {'armature': kk.name, 'collections': [c.name for c in bpy.data.collections], 'bones': {}}
for b in kk.data.bones:
    h = kk.matrix_world @ b.head_local; t = kk.matrix_world @ b.tail_local
    res['bones'][b.name] = {'parent': b.parent.name if b.parent else None, 'body': is_body(b.name),
        'head': [round(x, 4) for x in h], 'tail': [round(x, 4) for x in t], 'verts': vcnt.get(b.name, 0),
        'w': round(wsum.get(b.name, 0), 1), 'children': [c.name for c in b.children]}
json.dump(res, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
print('DONE', len(res['bones']))
