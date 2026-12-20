"""Look test (skin too white / cloth flat): build the extra albedo/emissive PNGs from the KKBP light/dark atlases.
  t1: <name>_dark.png = KKBP main.dark, used as the emissive map (albedo keeps main.light = the existing PNG).
  t2: <name>.png = linear 50/50 mix of main.light and main.dark, saturation x1.15 (one map for albedo + emissive).
The eyes are skipped (eyes stay on main.light in both). Alpha comes from the existing phase-3 PNG (cut at 127), RGB under
alpha 0 is filled with pull-push, same as p3_prepare_textures.py.
Usage: python p6_prepare_look_textures.py <fbx_textures dir> <phase-3 png dir with textures.json> <t1|t2> <out_dir> <skip>
(skip: comma-separated texture names that keep main.light, e.g. alice_eyes; write - for none)"""
import sys, json
from pathlib import Path
from PIL import Image
import numpy as np

src, p3, mode, out = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], Path(sys.argv[4])
assert mode in ('t1', 't2')
out.mkdir(parents=True, exist_ok=True)
SKIP = set() if sys.argv[5] == '-' else set(sys.argv[5].split(','))
SAT = 1.15


def pull_push(rgb, mask):
    if mask.all() or min(mask.shape) <= 1:
        if not mask.any():
            return np.zeros_like(rgb)
        o = rgb.copy(); o[~mask] = rgb[mask].mean(0); return o
    h, w = mask.shape
    h2, w2 = (h + 1) // 2, (w + 1) // 2
    pr = np.zeros((h2 * 2, w2 * 2, 3)); pm = np.zeros((h2 * 2, w2 * 2))
    pr[:h, :w] = rgb * mask[..., None]; pm[:h, :w] = mask
    s_rgb = pr.reshape(h2, 2, w2, 2, 3).sum((1, 3)); s_m = pm.reshape(h2, 2, w2, 2).sum((1, 3))
    cm = s_m > 0
    coarse = np.zeros((h2, w2, 3)); coarse[cm] = s_rgb[cm] / s_m[cm][:, None]
    coarse = pull_push(coarse, cm)
    up = coarse.repeat(2, 0).repeat(2, 1)[:h, :w]
    o = rgb.copy(); o[~mask] = up[~mask]
    return o


to_lin = lambda c: np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
to_srgb = lambda c: np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(np.maximum(c, 0), 1 / 2.4) - 0.055)
report = {}
for mat, v in json.loads((p3 / 'textures.json').read_text(encoding='utf-8')).items():
    name, size = v['name'], v['size']
    if name in SKIP:
        continue
    stem = mat.replace(' Atlas Blended', '').replace(' Atlas', '')
    ref = Image.open(p3 / f'{name}.png').convert('RGBA')
    assert ref.size == (size, size)
    keep = np.asarray(ref)[..., 3] > 127

    def load(kind):
        im = Image.open(src / f'{stem} main.{kind}.png').convert('RGBA')
        if im.size != (size, size):
            im = im.resize((size, size), Image.LANCZOS)
        return np.asarray(im)[..., :3].astype(np.float64) / 255
    dark = load('dark')
    if mode == 't1':
        rgb, outname = dark, f'{name}_dark'
    else:
        m = 0.5 * (to_lin(load('light')) + to_lin(dark))
        lum = (m @ np.array([0.2126, 0.7152, 0.0722]))[..., None]
        rgb, outname = to_srgb(np.clip(lum + (m - lum) * SAT, 0, 1)), name
    rgb = pull_push(rgb * 255, keep)
    rgba = np.dstack([rgb, np.where(keep, 255.0, 0.0)])
    Image.fromarray(np.clip(rgba + 0.5, 0, 255).astype(np.uint8), 'RGBA').save(out / f'{outname}.png')
    sel = rgb[keep] / 255
    report[outname] = {'size': size, 'mean_rgb': [round(x, 3) for x in sel.mean(0)]}
    print(mode, outname, size, report[outname]['mean_rgb'])
(out / f'{mode}_textures.json').write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
