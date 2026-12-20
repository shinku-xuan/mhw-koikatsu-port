"""Re-import an exported mrl3 (Blender 4.5 + MHW Model Editor) and print its materials as JSON.
Usage: blender -b --factory-startup? (no: needs addon) blender -b --python p3_verify_mrl3.py -- <file.mrl3>"""
import sys as _kk_sys, os as _kk_os  # kkport: path arguments -> absolute (Blender resolves relative render/export paths against C:\)
if '--' in _kk_sys.argv:
    _kk_i = _kk_sys.argv.index('--')
    _kk_sys.argv[_kk_i + 1:] = [_kk_os.path.abspath(x) if not x.startswith('-') and ('/' in x or '\\' in x or _kk_os.path.exists(x) or _kk_os.path.splitext(x)[1].lower() in ('.blend', '.fbx', '.mod3', '.mrl3', '.ctc', '.ccl', '.json', '.png', '.zip', '.tex', '.dds', '.txt')) else x for x in _kk_sys.argv[_kk_i + 1:]]
import sys, json
from pathlib import Path
import bpy
p = Path(sys.argv[sys.argv.index('--') + 1])
before = set(bpy.data.objects)
bpy.ops.mhw_mrl3.import_mhw_mrl3(filepath=str(p), directory=str(p.parent), files=[{'name': p.name}])
out = []
for o in [o for o in bpy.data.objects if o not in before and o.get('~TYPE') == 'MHW_MRL3_MATERIAL']:
    m = o.mhw_mrl3_material
    out.append({'name': m.materialName, 'hash': m.materialNameHash, 'mmtr': m.mmtrName,
                'surface': list(m.surfaceCoef), 'alpha': list(m.alphaCoef),
                'maps': {i.name: i.value for i in m.mapList_items},
                'props': {i.name: (list(i.value) if hasattr(i.value, '__len__') and not isinstance(i.value, str) else i.value)
                          for i in m.propertyBlock_items} if hasattr(m.propertyBlock_items[0], 'value') else len(m.propertyBlock_items)})
print('MRL3_DUMP', json.dumps(out, ensure_ascii=False, default=lambda x: list(x)))
