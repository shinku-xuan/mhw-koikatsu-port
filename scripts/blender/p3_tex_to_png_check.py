"""Blender 4.5: decode one MHW .tex back to PNG (tex -> dds with the addon, dds -> png with its texconv) for checking.
Usage: blender -b --python p3_tex_to_png_check.py -- <file.tex> <out_dir>"""
import sys as _kk_sys, os as _kk_os  # kkport: path arguments -> absolute (Blender resolves relative render/export paths against C:\)
if '--' in _kk_sys.argv:
    _kk_i = _kk_sys.argv.index('--')
    _kk_sys.argv[_kk_i + 1:] = [_kk_os.path.abspath(x) if not x.startswith('-') and ('/' in x or '\\' in x or _kk_os.path.exists(x) or _kk_os.path.splitext(x)[1].lower() in ('.blend', '.fbx', '.mod3', '.mrl3', '.ctc', '.ccl', '.json', '.png', '.zip', '.tex', '.dds', '.txt')) else x for x in _kk_sys.argv[_kk_i + 1:]]
import sys, importlib, os, ctypes
from pathlib import Path
import bpy
tex, out = sys.argv[sys.argv.index('--') + 1:]
base = next(n for n in sys.modules if n.endswith('modules.ddsconv.texconv')).rsplit('.ddsconv.texconv', 1)[0]
texfn = importlib.import_module(base + '.tex.tex_function')
filetex = importlib.import_module(base + '.tex.file_tex')
texconv = importlib.import_module(base + '.ddsconv.texconv')
os.makedirs(out, exist_ok=True)
t = filetex.MHWTexFile(); t.read(tex)
dds = os.path.join(out, Path(tex).stem + '.dds')
texfn.convertTexFileToDDS(t.tex, dds)
ctypes.windll.ole32.CoInitializeEx(None, 0)
tc = texconv.Texconv()
args = ['-ft', 'png', '-o', out, '-y', '--', dds]
argv = (ctypes.c_wchar_p * len(args))(*[ctypes.c_wchar_p(a) for a in args])
err = ctypes.create_unicode_buffer(512)
r = tc.dll.texconv(len(args), argv, False, False, False, err, 512)
print('DECODED', r, err.value, os.path.exists(os.path.join(out, Path(tex).stem + '.png')))
