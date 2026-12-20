"""Compose the p2_render_compare outputs into one sheet: per view original | fitted, with MHW joint guide lines.
Usage: python p2_compose_compare.py <prefix> <out.png> [title]"""
import sys, json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
prefix, out = sys.argv[1], sys.argv[2]
title = sys.argv[3] if len(sys.argv) > 3 else ''
g = json.load(open(prefix + '_guides.json'))['guides']
sys.path.insert(0, str(Path(__file__).resolve().parent))
import kkport_env
font = kkport_env.font(26)
small = kkport_env.font(20)
views = [('front', '正面'), ('side', '侧面'), ('back', '背面')]
W, H = 1000, 1100
sheet = Image.new('RGB', (W * 6, H + 110), 'white')
d = ImageDraw.Draw(sheet)
d.text((20, 10), title, fill=(20, 20, 20), font=font)
for i, (v, cn) in enumerate(views):
    for j, (tag, lab) in enumerate((('orig', '原比例（等比放大）'), ('fit', '贴合 MHW 骨架后'))):
        im = Image.open(f'{prefix}_{v}_{tag}.png').convert('RGB')
        x = (i * 2 + j) * W
        sheet.paste(im, (x, 100))
        dd = ImageDraw.Draw(sheet)
        for name, y in g.items():
            for xx in range(x, x + W, 16):
                dd.line([(xx, 100 + y), (xx + 8, 100 + y)], fill=(230, 60, 60), width=2)
            if j == 0:
                dd.text((x + 6, 100 + y - 24), name, fill=(200, 40, 40), font=small)
        dd.text((x + 20, 55), f'{cn} · {lab}', fill=(20, 20, 20), font=font)
    d.line([(i * 2 * W, 50), (i * 2 * W, H + 110)], fill=(120, 120, 120), width=3)
sheet.save(out)
small_sheet = sheet.resize((sheet.width // 2, sheet.height // 2))
small_sheet.save(out.replace('.png', '_half.png'))
print('SHEET', out)
