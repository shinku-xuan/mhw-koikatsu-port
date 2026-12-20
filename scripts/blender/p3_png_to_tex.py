"""Blender 4.5 (MHW Model Editor enabled): convert PNGs to DDS (BC7 sRGB, full mips) with the addon's texconv,
then to MHW .tex with the addon's converter. Also reads every .tex back and checks size/format/mips.
Usage: blender -b --python p3_png_to_tex.py -- <png_dir> <dds_dir> <tex_out_dir> [name]
The texconv DLL crashes on its second call in one background session, so run one process per [name]."""
import sys as _kk_sys, os as _kk_os  # kkport: path arguments -> absolute (Blender resolves relative render/export paths against C:\)
if '--' in _kk_sys.argv:
    _kk_i = _kk_sys.argv.index('--')
    _kk_sys.argv[_kk_i + 1:] = [_kk_os.path.abspath(x) if not x.startswith('-') and ('/' in x or '\\' in x or _kk_os.path.exists(x) or _kk_os.path.splitext(x)[1].lower() in ('.blend', '.fbx', '.mod3', '.mrl3', '.ctc', '.ccl', '.json', '.png', '.zip', '.tex', '.dds', '.txt')) else x for x in _kk_sys.argv[_kk_i + 1:]]
import sys, importlib, glob, os, json
from pathlib import Path
import bpy
argv = sys.argv[sys.argv.index('--') + 1:]
png_dir, dds_dir, tex_dir = map(Path, argv[:3])
only = argv[3] if len(argv) > 3 else None
dds_dir.mkdir(parents=True, exist_ok=True); tex_dir.mkdir(parents=True, exist_ok=True)
base = next(n for n in sys.modules if n.endswith('modules.ddsconv.texconv')).rsplit('.ddsconv.texconv', 1)[0]
texconv = importlib.import_module(base + '.ddsconv.texconv')
texfn = importlib.import_module(base + '.tex.tex_function')
filetex = importlib.import_module(base + '.tex.file_tex')
import ctypes
tc = texconv.Texconv()

def to_dds(png, fmt, out):
    # same arguments as the addon's convert_to_dds, but with init_com=True: WIC needs COM, which background
    # Blender has not initialised (otherwise texconv fails with 80004002).
    args = ['-f', fmt, '-srgb', '-o', out, '-y', '--', os.path.normpath(png)]
    argv = (ctypes.c_wchar_p * len(args))(*[ctypes.c_wchar_p(a) for a in args])
    err = ctypes.create_unicode_buffer(512)
    if tc.dll.texconv(len(args), argv, False, True, False, err, 512) != 0:
        raise RuntimeError(err.value)
    return os.path.join(out, Path(png).stem + '.dds')
res = {}
for png in sorted(png_dir.glob('*.png')):
    if only and png.stem != only:
        continue
    dds = to_dds(str(png), 'BC7_UNORM_SRGB', str(dds_dir))
    texfn.convertDDSFileToTex([dds], str(tex_dir / (png.stem + '.tex')))
    t = filetex.MHWTexFile(); t.read(str(tex_dir / (png.stem + '.tex')))
    h = t.tex.header
    res[png.stem] = {'w': h.width, 'h': h.height, 'format': h.formatName, 'mips': h.mipCount,
                     'bytes': os.path.getsize(tex_dir / (png.stem + '.tex'))}
    print('TEX', png.stem, res[png.stem])

