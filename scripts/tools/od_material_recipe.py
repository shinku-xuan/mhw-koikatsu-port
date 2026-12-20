r"""Apply in-game-confirmed material recipes to an mrl3 (plain Python, byte level; never via the addon).

Recipes (confirmed in game with material test packs; table and values: references/06_材质配方与素材下载.md):
  fabric_detail  PL_Mt + OpenGL detail normal + roughness (Koikatsu-look settings kept)
                 params: normal = "satin" | "leather" | <tex path>; roughness (default 0.3);
                         tiling = s, or uv_density (UV units per metre) + period (metres of one texture tile)
  gauze_mesh     PL_Mt opaque settings [0,225][0,112,4,4]; transparency = albedo alpha (visible coarse weave)
  alpha_blend    PL_Mt alpha blend [1,225][0,112,1,0]; transparency = albedo alpha (smooth, acrylic-like)
  alpha_param    PL_Mt [11,225][128,112,5,0]; whole-part opacity = BaseMapFactor A (param opacity, default 0.35)
  glow           PL_Mt self-illumination: tEmissiveMap = param emissive (default: the target's albedo),
                 fEmissiveMapFactor = param strength (default 10; 3 showed no glow in game). Replaces the
                 Koikatsu-look *_dark emissive of that material, so use it on glowing parts only.
  metal          PL_Mt + flat RMT rcp_metal_RMT (R 255 = roughness x param, G 255 = metal) + fMetalic 1
                 params: roughness (default 0.25 polished; 0.4 brushed), rmt = <own RMT path> (e.g. metal only
                 where G=255, then use roughness 1), pbr (default true: base 1, emissive off -- the setting it
                 was verified with; false keeps the Koikatsu-look emissive, not tested in game)
  sequin         metal + rcp_sparkle_NM detail normal (4 px facets, 256 per tile); roughness default 0.15;
                 tiling = s, or uv_density + facet (metres per facet, default 0.003)
                 (round 4: gold/silver/buttons/sequins confirmed; fMetalic alone without an RMT map does nothing)
  -- the next four need "src" = a material block the user owns (not shipped), see LIBRARY below --
  stocking       a VFX_EmissiveFog_Mt block (checked values: fDotOpacity 0.35, fDotOpacityFactor 1.4, bDotInverse 1)
  transparent    a vanilla Transparent_Mt block
  acrylic        a VFX_DistDisp_Mt block, no distortion, cube map
  glass_water    a VFX_DistDisp_Mt block + ripple normal
  (param albedo = "target" (default) | <tex path> | "recipe" = keep the source block's own albedo)
Every recipe also accepts "props": {...} and "tex": {...} overrides (field / slot names as in the addon dictionaries).

Job json:
{"target": <in.mrl3>, "texdir": "pl\\<package dir>\\",
 "recipe_tex_dir": <folder with rcp_*.tex from fetch_recipe_textures.py>   (optional, default <workspace>/recipe_tex/tex)
 "materials": {"<material name>": {"recipe": "metal"}, "<name2>": {"recipe": "fabric_detail", "normal": "satin",
               "uv_density": 0.95, "period": 0.26, "roughness": 0.3}, ...}}
Materials not listed are copied byte for byte (by name hash). Recipe textures land in <texdir>rcp_*; the report
(<out>.recipes.json) lists them and gives the kk_assemble_package tex_sources entry that copies them from
recipe_tex_dir. Other fabric normals: convert a Fabric-library *_nor_gl_* / *_NormalGL image to BC5
(name it *_NM so the converter skips sRGB) and pass its package path as "normal".
Usage: python -I od_material_recipe.py <job.json> <out.mrl3>"""
import json
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import od_mrl3_tool as M  # noqa: E402

# The recipe textures (rcp_*.tex) are NOT shipped: make them with fetch_recipe_textures.py (asks before downloading)
# and give their folder as job "recipe_tex_dir" (default: <workspace>/recipe_tex/tex).
PL = 'PL_Mt'
HEADERS = {'gauze_mesh': ([0, 225], [0, 112, 4, 4]), 'alpha_blend': ([1, 225], [0, 112, 1, 0]),
           'alpha_param': ([11, 225], [128, 112, 5, 0])}
# Recipes that replace the whole material with another shader. Their source material blocks are NOT shipped (they
# came from vanilla files and from other authors' mods); the job must name a source the user owns:
#   "<mat>": {"recipe": "transparent", "src": {"mrl3": <file>, "name": <material> | "hash": <int>}}
# e.g. a vanilla Transparent_Mt material extracted from the user's own game. Default albedo per recipe:
LIBRARY = {'stocking': 'target', 'transparent': 'target', 'acrylic': 'target', 'glass_water': 'target'}


def main():
    job = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
    out = Path(sys.argv[2])
    if out.exists():
        raise SystemExit(f'refusing to overwrite {out}')
    target, texdir = job['target'], job['texdir']
    sys.path.insert(0, str(HERE)); import kkport_env
    RTEX = Path(job.get('recipe_tex_dir') or (kkport_env.get('workspace') / 'recipe_tex' / 'tex'))
    if not (texdir.startswith('pl\\') and texdir.endswith('\\')):
        raise SystemExit('texdir must look like pl\\<dir>\\')
    tf = M.parse(target)
    by_hash = {m['nameHash']: m for m in tf['mats']}

    def albedo_of(m):
        r = next((r for r in m['res'] if r['name'].startswith('tAlbedoMap') and r['value']), None)
        return tf['tex'][r['value'] - 1][1] if r else None

    from od_mrl3_build import cb_fields  # same layout code the builder uses
    listed = {}
    for name, cfg in job['materials'].items():
        h = M.nhash(name)
        if h not in by_hash:
            raise SystemExit(f'material {name} not in {target}')
        listed[h] = (name, cfg)
    mats, notes = [], []
    for m in tf['mats']:
        if m['nameHash'] not in listed:
            mats.append({'src': {'mrl3': target, 'hash': m['nameHash']}})
            continue
        name, cfg = listed[m['nameHash']]
        rc = cfg['recipe']
        ent = {'name': name}
        tex, props = {}, {}
        if rc in ('fabric_detail', 'glow', 'metal', 'sequin') or rc in HEADERS:
            if m['mmtr'] != PL:
                raise SystemExit(f'{name}: recipe {rc} needs PL_Mt, material is {m["mmtr"]}')
            ent['src'] = {'mrl3': target, 'hash': m['nameHash']}
            if rc in ('metal', 'sequin'):
                rough = cfg.get('roughness', 0.25 if rc == 'metal' else 0.15)
                tex['tRMTMap'] = cfg.get('rmt', texdir + 'rcp_metal_RMT')
                props.update({'fMetalic__uiUNorm': 1.0, 'fRoughness__uiUNorm': rough})
                if cfg.get('pbr', True):
                    off, fc, c = cb_fields(m)['fBaseMapFactor__uiColor'][0]
                    a_ = struct.unpack_from(f'<{c}{fc}', m['block'], off)[3]
                    props['fBaseMapFactor__uiColor'] = [1.0, 1.0, 1.0, a_]
                    props['fEmissiveMapFactor__uiColor'] = [0.0, 0.0, 0.0]
                    tex['tEmissiveMap'] = 'Assets\\default_tex\\null_black'
                if rc == 'sequin':
                    s = cfg.get('tiling') or round(1 / cfg['uv_density'] / (cfg.get('facet', 0.003) * 256), 3)
                    tex['tDetailNormalMap'] = texdir + 'rcp_sparkle_NM'
                    props.update({'fDetailNormalBlend__uiUNorm': 1.0, 'fUVTransformDetailNormal': [0.0, 0.0, s, s]})
                notes.append(f'{name}: {rc} rmt={tex["tRMTMap"]} roughness={rough} pbr={cfg.get("pbr", True)}')
            elif rc == 'glow':
                em = cfg.get('emissive', 'target')
                em = albedo_of(m) if em == 'target' else em
                s = float(cfg.get('strength', 10.0))
                tex['tEmissiveMap'] = em
                props['fEmissiveMapFactor__uiColor'] = [s, s, s]
                notes.append(f'{name}: glow emissive={em} strength={s}')
            elif rc == 'fabric_detail':
                nm = cfg['normal']
                nm = {'satin': texdir + 'rcp_satin_NM', 'leather': texdir + 'rcp_leather_NM'}.get(nm, nm)
                s = cfg.get('tiling') or round(1 / cfg['uv_density'] / cfg['period'], 3)
                tex['tDetailNormalMap'] = nm
                props.update({'fRoughness__uiUNorm': cfg.get('roughness', 0.3), 'fDetailNormalBlend__uiUNorm': 1.0,
                              'fUVTransformDetailNormal': [0.0, 0.0, s, s]})
                notes.append(f'{name}: fabric_detail normal={nm} tiling={s}')
            else:
                ent['surface'], ent['alpha'] = HEADERS[rc]
                if rc == 'alpha_param':
                    off, fc, c = cb_fields(m)['fBaseMapFactor__uiColor'][0]
                    rgb = list(struct.unpack_from(f'<{c}{fc}', m['block'], off))[:3]
                    props['fBaseMapFactor__uiColor'] = rgb + [cfg.get('opacity', 0.35)]
                notes.append(f'{name}: {rc} (transparency comes from the albedo alpha)' if rc != 'alpha_param'
                             else f'{name}: alpha_param opacity={props["fBaseMapFactor__uiColor"][3]}')
        elif rc in LIBRARY:
            alb_default = LIBRARY[rc]
            if 'src' not in cfg:
                raise SystemExit(f'{name}: recipe "{rc}" needs "src": {{"mrl3": ..., "name": ...}} (a material you own; '
                                 f'the skill does not ship these shader blocks)')
            ent['src'] = cfg['src']
            alb = cfg.get('albedo', alb_default)
            if alb == 'target':
                alb = albedo_of(m)
                if not alb:
                    raise SystemExit(f'{name}: target has no albedo; give "albedo"')
            if alb != 'recipe':
                tex['tAlbedoMap'] = alb
            notes.append(f'{name}: {rc} src={cfg["src"]} albedo={tex.get("tAlbedoMap", "(source)")}')
        else:
            raise SystemExit(f'{name}: unknown recipe {rc}')
        tex.update(cfg.get('tex', {})); props.update(cfg.get('props', {}))
        if tex:
            ent['tex'] = tex
        if props:
            ent['props'] = props
        mats.append(ent)
    spec = {'header_from': target, 'materials': mats}
    spec_path = out.with_suffix('.build_spec.json')
    json.dump(spec, open(spec_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    r = subprocess.run([sys.executable, '-I', str(HERE / 'od_mrl3_build.py'), str(spec_path), str(out)],
                       capture_output=True, text=True, encoding='utf-8')
    sys.stdout.write(r.stdout); sys.stderr.write(r.stderr)
    if r.returncode:
        raise SystemExit('build failed')
    rcp = sorted({p for _, p in M.parse(out)['tex'] if p.startswith(texdir + 'rcp_')})
    missing = [p for p in rcp if not (RTEX / (p[len(texdir):] + '.tex')).exists()]
    rep = {'job': sys.argv[1], 'out': str(out), 'notes': notes, 'recipe_textures': rcp, 'missing_recipe_textures': missing,
           'tex_sources_entry': {texdir + 'rcp_': str(RTEX)}}
    json.dump(rep, open(out.with_suffix('.recipes.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    for n in notes:
        print('RECIPE', n)
    print('RECIPE_TEXTURES', rcp, 'missing:', missing)
    if missing:
        raise SystemExit(f'recipe textures missing in {RTEX}: run fetch_recipe_textures.py (ask the user before downloading) '
                         f'and convert with p3_png_to_tex.py')


if __name__ == '__main__':
    main()
