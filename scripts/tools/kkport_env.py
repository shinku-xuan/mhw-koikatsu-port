"""Machine-specific paths for the mhw-koikatsu-port scripts, in one place.

Lookup order for every key: environment variable -> kkport.json -> automatic search.
kkport.json is searched in: $MHWKK_CONFIG (a file path) -> current working directory -> the skill root
(one level above scripts/). Copy templates/kkport.example.json to your workspace as kkport.json and fill it in.

keys (env var):
  workspace        (MHWKK_WORKSPACE)   your working folder (projects, Output, Temp); default = current directory
  blender45        (MHWKK_B45)         Blender 4.5.x executable with MHW Model Editor
  blender52        (MHWKK_B52)         Blender 5.2.x executable with KKBP
  mhw_plugin_dir   (MHWKK_PLUGIN_DIR)  .../addons/MHW_Model_Editor
  mhw_chunk_dir    (MHWKK_CHUNK_DIR)   .../Monster Hunter World/chunk
  mhwnochunk_dir   (MHWKK_NOCHUNK_DIR) folder with MHWNoChunk.exe
  font             (MHWKK_FONT)        a TTF/TTC with CJK glyphs for preview captions
Works in plain Python and inside Blender."""
import json, os, sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[2]
_ENV = {'workspace': 'MHWKK_WORKSPACE', 'blender45': 'MHWKK_B45', 'blender52': 'MHWKK_B52',
        'mhw_plugin_dir': 'MHWKK_PLUGIN_DIR', 'mhw_chunk_dir': 'MHWKK_CHUNK_DIR',
        'mhwnochunk_dir': 'MHWKK_NOCHUNK_DIR', 'font': 'MHWKK_FONT'}


def _config():
    cands = []
    if os.environ.get('MHWKK_CONFIG'):
        cands.append(Path(os.environ['MHWKK_CONFIG']))
    cands += [Path.cwd() / 'kkport.json', SKILL_ROOT / 'kkport.json']
    for c in cands:
        if c.is_file():
            return json.loads(c.read_text(encoding='utf-8'))
    return {}


def get(key, required=True):
    v = os.environ.get(_ENV[key]) or _config().get(key)
    if not v:
        v = _AUTO.get(key, lambda: None)()
    if v is None and required:
        raise SystemExit(f'kkport: "{key}" is not set. Set env {_ENV[key]} or add it to kkport.json '
                         f'(template: templates/kkport.example.json).')
    return Path(v) if v is not None else None


def _auto_plugin():
    if 'bpy' in sys.modules:                       # inside Blender: ask the add-on system
        import addon_utils
        for m in addon_utils.modules():
            if m.__name__.endswith('MHW_Model_Editor'):
                return str(Path(m.__file__).parent)
    b45 = os.environ.get('MHWKK_B45') or _config().get('blender45')
    cands = []
    if b45:
        cands += list(Path(b45).parent.glob('portable/scripts/addons/MHW_Model_Editor'))
        cands += list(Path(b45).parent.glob('4.5/scripts/addons/MHW_Model_Editor'))
    if os.environ.get('APPDATA'):
        cands += list(Path(os.environ['APPDATA']).glob('Blender Foundation/Blender/4.*/scripts/addons/MHW_Model_Editor'))
    return str(cands[0]) if cands else None


def _auto_font():
    for c in (r'C:\Windows\Fonts\msyh.ttc', r'C:\Windows\Fonts\simhei.ttf', '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',
              '/System/Library/Fonts/PingFang.ttc'):
        if Path(c).exists():
            return c
    return None


_AUTO = {'workspace': lambda: str(Path.cwd()), 'mhw_plugin_dir': _auto_plugin, 'font': _auto_font}


def plugin_dict_dir():
    """MHW Model Editor's mrl3 dictionaries (master_material_dict.json, property_dict.json)."""
    d = get('mhw_plugin_dir') / 'addons' / 'MHW_Model_Editor' / 'modules' / 'mrl3' / 'dict'
    if not d.is_dir():
        d2 = get('mhw_plugin_dir') / 'modules' / 'mrl3' / 'dict'
        d = d2 if d2.is_dir() else d
    if not d.is_dir():
        raise SystemExit(f'kkport: mrl3 dictionaries not found under {get("mhw_plugin_dir")}')
    return d


def font(size=24):
    """PIL ImageFont with CJK glyphs, or PIL's default font."""
    from PIL import ImageFont
    f = get('font', required=False)
    return ImageFont.truetype(str(f), size) if f else ImageFont.load_default()
