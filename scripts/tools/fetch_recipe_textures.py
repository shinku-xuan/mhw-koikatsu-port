r"""Make the rcp_* textures that od_material_recipe.py's recipes need. NOTHING is downloaded without --yes.

The skill does not ship these textures. Two are made from CC0 photo-scanned normal maps that must be downloaded from
Poly Haven (polyhaven.com, CC0 1.0); the others are generated locally:
  rcp_satin_NM    <- Poly Haven "crepe_satin"    crepe_satin_nor_gl_2k.png     (download ~22.8 MB)
  rcp_leather_NM  <- Poly Haven "leather_red_03" leather_red_03_nor_gl_2k.jpg  (download ~2.2 MB)
  rcp_metal_RMT   generated: 256x256 flat RGB (255, 255, 0)  (R = roughness x param, G = metal)
  rcp_sparkle_NM  generated: 1024x1024 OpenGL normal, 4 px facets with random tilt (seed 11), for "sequin"
Normal maps are scaled (not cropped) to 1024x1024 so they stay tileable, OpenGL convention (MHW uses OpenGL normals).

AGENT RULE: run first WITHOUT --yes. It prints what would be downloaded (file, source page, licence, size) and exits
with code 2. Show that list to the user and ask whether to download; only after a clear yes run again with --yes.
If the user says no, use only the locally generated textures (recipes "metal", "sequin", "glow", "gauze_mesh",
"alpha_blend", "alpha_param" work without downloads; "fabric_detail" then needs the user's own normal map).

Usage: python -I fetch_recipe_textures.py <out_dir> [--yes] [--only satin,leather,metal,sparkle]
Writes <out_dir>/png/*.png, <out_dir>/downloads/ (originals, md5-checked) and sources.json.
Then convert each PNG with Blender (one process per texture):
  blender -b --python scripts/blender/p3_png_to_tex.py -- <out_dir>/png <out_dir>/dds <out_dir>/tex <name>"""
import sys, json, hashlib, urllib.request
from pathlib import Path

DL = {
    'satin': {'name': 'rcp_satin_NM', 'file': 'crepe_satin_nor_gl_2k.png', 'page': 'https://polyhaven.com/a/crepe_satin',
              'url': 'https://dl.polyhaven.org/file/ph-assets/Textures/png/2k/crepe_satin/crepe_satin_nor_gl_2k.png',
              'size': 22840088, 'md5': '3d47330e21b6478098ed93c9d861e7ea', 'authors': 'colormass (photography), Rico Cilliers (processing)'},
    'leather': {'name': 'rcp_leather_NM', 'file': 'leather_red_03_nor_gl_2k.jpg', 'page': 'https://polyhaven.com/a/leather_red_03',
                'url': 'https://dl.polyhaven.org/file/ph-assets/Textures/jpg/2k/leather_red_03/leather_red_03_nor_gl_2k.jpg',
                'size': 2211401, 'md5': '02ef954c141ffd34f853de8a8e98fa43', 'authors': 'Rob Tuytel'},
}
GEN = ('metal', 'sparkle')

args = sys.argv[1:]
out = Path(args[0])
yes = '--yes' in args
only = set(args[args.index('--only') + 1].split(',')) if '--only' in args else set(DL) | set(GEN)
want_dl = [k for k in DL if k in only]
if want_dl and not yes:
    print('These files would be downloaded (licence CC0 1.0, public domain):')
    for k in want_dl:
        d = DL[k]
        print(f"  {d['file']}  {d['size'] / 1e6:.1f} MB  from {d['url']}  (asset page {d['page']}, by {d['authors']})")
    print('Ask the user. Re-run with --yes to download, or with --only metal,sparkle to skip downloads.')
    sys.exit(2)

from PIL import Image
import numpy as np

(out / 'png').mkdir(parents=True, exist_ok=True)
(out / 'downloads').mkdir(parents=True, exist_ok=True)
src = {}
for k in want_dl:
    d = DL[k]
    f = out / 'downloads' / d['file']
    if not f.exists():
        req = urllib.request.Request(d['url'], headers={'User-Agent': 'mhw-koikatsu-port/1.0'})
        with urllib.request.urlopen(req, timeout=120) as r:
            f.write_bytes(r.read())
    h = hashlib.md5(f.read_bytes()).hexdigest()
    if h != d['md5']:
        raise SystemExit(f"md5 mismatch for {f.name}: {h} (expected {d['md5']}); the file may have changed upstream - "
                         f"delete it and check {d['page']}")
    Image.open(f).convert('RGB').resize((1024, 1024), Image.LANCZOS).save(out / 'png' / f"{d['name']}.png")
    src[d['name']] = {k2: d[k2] for k2 in ('file', 'page', 'url', 'md5', 'authors')} | {'license': 'CC0 1.0'}
if 'metal' in only:
    Image.new('RGB', (256, 256), (255, 255, 0)).save(out / 'png' / 'rcp_metal_RMT.png')
    src['rcp_metal_RMT'] = {'generated': 'flat (255,255,0)'}
if 'sparkle' in only:
    rng = np.random.default_rng(11)
    cells = rng.normal(0, 0.55, (256, 256, 2)).clip(-0.8, 0.8)
    n = np.repeat(np.repeat(cells, 4, 0), 4, 1)
    nz = np.sqrt(np.clip(1 - (n ** 2).sum(-1), 0.15, 1))
    nm = np.dstack([n[..., 0], n[..., 1], nz]); nm /= np.linalg.norm(nm, axis=-1, keepdims=True)
    Image.fromarray(((nm * 0.5 + 0.5) * 255).round().astype(np.uint8), 'RGB').save(out / 'png' / 'rcp_sparkle_NM.png')
    src['rcp_sparkle_NM'] = {'generated': '4 px facets, seed 11'}
(out / 'sources.json').write_text(json.dumps(src, ensure_ascii=False, indent=1), encoding='utf-8')
print('RECIPE_TEX', sorted(src))
