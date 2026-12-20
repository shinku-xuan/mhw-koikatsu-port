"""Phase 3: prepare MHW albedo PNGs from the KKBP atlases: rename to <prefix>_*, resize, and make alpha binary
(cut at alpha > 127 by default; per atlas "alpha_cut" in character.json, e.g. 64 for tights whose alpha sits at 124-126).
- v3 fix: the pantyhose used to be cut at alpha > 0, but its atlas has ~86k nearly black pixels with alpha 1-15 (the
  faded stocking top above the DD-724 band, invisible in KK) -> they became opaque "black shorts" in game. The
  pantyhose's real coverage is alpha 192-255; its colour already carries the skin showing through ("Blended").
- RGB under alpha 0 is filled with the nearest opaque colours (pull-push), so texture filtering/mips do not pull
  black into the cut edges.
Writes <out_dir>/<name>.png and textures.json (atlas material -> name).
Usage: python p3_prepare_textures.py <character.json> <fbx_textures dir> <out_dir>"""
import sys, json
from pathlib import Path
from PIL import Image
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
import kkport_character
CH = kkport_character.load(sys.argv[1])
src, out = Path(sys.argv[2]), Path(sys.argv[3])
out.mkdir(parents=True, exist_ok=True)
TEX = {k: (v['name'], v['size'], v['alpha_cut']) for k, v in CH['atlases'].items() if not v['alias']}   # atlas material -> (name, size, cut)
report = {}


def pull_push(rgb, mask):
    """Fill rgb where mask is False from the masked pixels: average down a 2x pyramid, fill back up (nearest)."""
    if mask.all() or min(mask.shape) <= 1:
        if not mask.any():
            return np.zeros_like(rgb)
        out = rgb.copy(); out[~mask] = rgb[mask].mean(0); return out
    h, w = mask.shape
    h2, w2 = (h + 1) // 2, (w + 1) // 2
    pr = np.zeros((h2 * 2, w2 * 2, 3)); pm = np.zeros((h2 * 2, w2 * 2))
    pr[:h, :w] = rgb * mask[..., None]; pm[:h, :w] = mask
    s_rgb = pr.reshape(h2, 2, w2, 2, 3).sum((1, 3)); s_m = pm.reshape(h2, 2, w2, 2).sum((1, 3))
    cm = s_m > 0
    coarse = np.zeros((h2, w2, 3)); coarse[cm] = s_rgb[cm] / s_m[cm][:, None]
    coarse = pull_push(coarse, cm)
    up = coarse.repeat(2, 0).repeat(2, 1)[:h, :w]
    out = rgb.copy(); out[~mask] = up[~mask]
    return out
for mat, (name, size, cut) in TEX.items():
    stem = mat.replace(' Atlas Blended', '').replace(' Atlas', '')
    im = Image.open(src / f'{stem} main.light.png').convert('RGBA')
    if im.size != (size, size):
        im = im.resize((size, size), Image.LANCZOS)
    arr = np.asarray(im).astype(np.float64)
    keep = arr[..., 3] > cut
    rgb = pull_push(arr[..., :3], keep)
    rgba = np.dstack([rgb, np.where(keep, 255.0, 0.0)])
    im = Image.fromarray(np.clip(rgba + 0.5, 0, 255).astype(np.uint8), 'RGBA')
    a = im.split()[3]
    im.save(out / f'{name}.png')
    h = a.histogram()
    report[mat] = {'name': name, 'size': size, 'alpha_cut': cut, 'opaque_fraction': round(h[255] / sum(h), 3)}
    print(name, size, report[mat]['opaque_fraction'])
(out / 'textures.json').write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
