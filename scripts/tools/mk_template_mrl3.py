r"""Make the phase-3 material template (plain Python, byte level, via od_mrl3_build.py).

Source: the user's own vanilla f_body001_0000.mrl3, material Ch_Pl_Standard_Mt__25 (PL_Mt, the standard player shader).
Output: one material named "kkport_template" = that material with
  textures  tNormalMap -> null_NM, tRMTMap -> null_RMT, tColorMaskMap -> null_black,
            tAlbedoMap / tEmissiveMap -> placeholders (p3_setup_materials.py sets them per material),
            tAlbedoBlendMap stays Assets\default_tex\snow_Col_CMM (a game file, nothing to ship)
  params    fBaseMapFactor 0.5, fEmissiveMapFactor 1.5, bUseCMM off, fAnimEmitMin 1.3, fAnimEmitSpeed 2.0
These are the only differences between the vanilla material and the body template that the checked packages were
built from (all other 39 parameters are identical), so the result is equivalent to that template.

Usage: python -I mk_template_mrl3.py <vanilla_root> <out.mrl3>
  vanilla_root contains pl/f_equip/pl001_0000/body/mod/f_body001_0000.mrl3"""
import sys, json, subprocess, tempfile
from pathlib import Path

root, out = Path(sys.argv[1]), Path(sys.argv[2])
src = root / 'pl' / 'f_equip' / 'pl001_0000' / 'body' / 'mod' / 'f_body001_0000.mrl3'
if not src.exists():
    raise SystemExit(f'missing vanilla file: {src}')
if out.exists():
    raise SystemExit(f'refusing to overwrite {out}')
D = 'Assets\\default_tex\\'
spec = {'header_from': str(src), 'materials': [{
    'name': 'kkport_template', 'src': {'mrl3': str(src), 'name': 'Ch_Pl_Standard_Mt__25'},
    'tex': {'tAlbedoMap': D + 'null_white', 'tEmissiveMap': D + 'null_white', 'tNormalMap': D + 'null_NM',
            'tRMTMap': D + 'null_RMT', 'tColorMaskMap': D + 'null_black'},
    'props': {'fBaseMapFactor__uiColor': [0.5, 0.5, 0.5, 1.0], 'fEmissiveMapFactor__uiColor': [1.5, 1.5, 1.5],
              'bUseCMM': 0, 'fAnimEmitMin': 1.3, 'fAnimEmitSpeed': 2.0}}]}
with tempfile.TemporaryDirectory() as td:
    sp = Path(td) / 'template_spec.json'
    sp.write_text(json.dumps(spec, ensure_ascii=False, indent=1), encoding='utf-8')
    r = subprocess.run([sys.executable, '-I', str(Path(__file__).with_name('od_mrl3_build.py')), str(sp), str(out)])
if r.returncode:
    raise SystemExit(r.returncode)
print('TEMPLATE_MRL3', out)
