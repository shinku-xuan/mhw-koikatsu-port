"""Per-character settings, read from one json (template: templates/character_TEMPLATE.json).

{
 "kk_name": "<the character name as it appears in the KKBP atlas material names, e.g. 'Alice アリス'>",
 "prefix":  "<short lowercase ascii id, e.g. 'alice'; material names become <prefix>_<short>, textures go to pl\\<prefix>\\>",
 "texdir":  optional, default "pl\\<prefix>\\",
 "atlases": {"<atlas material, {C} = kk_name>": {"short": "face", "size": 4096, "alpha_cut": 127}, ...},
            ("alias": true = a second atlas material that uses the same texture as another entry with the same
             "short"; it is renamed in p3_setup_materials but not prepared again in p3_prepare_textures)
 "drop":    ["<atlas material without faces, e.g. teeth/tongue>", ...],
 "skin": "skin", "face": "face", "eyes": "eyes", "panst": "panst"   (shorts of those roles; optional)
}
Works in plain Python and inside Blender."""
import json
from pathlib import Path


def load(path):
    c = json.loads(Path(path).read_text(encoding='utf-8'))
    C, P = c['kk_name'], c['prefix']
    assert P.isascii() and P == P.lower() and ' ' not in P, 'prefix must be lowercase ascii without spaces'
    atl = {}
    for k, v in c['atlases'].items():
        v = {'short': v} if isinstance(v, str) else dict(v)
        atl[k.replace('{C}', C)] = {'name': f"{P}_{v['short']}", 'size': int(v.get('size', 2048)),
                                    'alpha_cut': int(v.get('alpha_cut', 127)), 'alias': bool(v.get('alias', False))}
    role = lambda r: f"{P}_{c.get(r, r)}"
    return {'kk_name': C, 'prefix': P, 'texdir': c.get('texdir', f'pl\\{P}\\'), 'atlases': atl,
            'drop': {d.replace('{C}', C) for d in c.get('drop', [])},
            'skin': role('skin'), 'face': role('face'), 'eyes': role('eyes'), 'panst': role('panst'), 'raw': c}
