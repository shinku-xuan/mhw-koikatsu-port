---
name: mhw-koikatsu-port
description: >-
  Port a Koikatsu (恋活/コイカツ) character exported with KKBP into a Monster Hunter: World female armour mod
  for 狩技MOD盒子 (Hunter's Mod Box): KKBP import in Blender 5.2, fitting onto the MHW skeleton in Blender 4.5 +
  MHW Model Editor, textures and mrl3 materials, CTC physics chains and CCL collision, black/flicker fixes,
  hidden slinger, packaging and offline verification. Use when the user wants to turn a Koikatsu / KKBP export
  into an MHW mod, or asks about any step of that pipeline (skirt clipping, eye flicker, floating feet, materials).
license: GPL-3.0-or-later (scripts); CC BY-SA 4.0 (documents) - see LICENSE and NOTICE.md
compatibility: Windows 10/11 x64; Blender 4.5.x LTS + MHW Model Editor (tested 4.5.14 + 0.12); Blender 5.2.x + KKBP with Pillow and Rigify (tested 5.2.6 + KKBP 2026.12.15; exporter DLL and add-on must be the same version); Koikatsu with BepInEx 5 + KKAPI; MHWNoChunk 3.x + Oodle DLL run from Windows PowerShell 5.1; Python 3.10+ with Pillow and numpy; a legal copy of Monster Hunter World (Iceborne). Setup details in references/00.
metadata:
  version: "0.1.1"
  language: zh-CN
---

# 恋活角色 → MHW 角色包（狩技MOD盒子）

把恋活（Koikatsu）角色经 KKBP 导出后，做成 MHW 女性防具 Mod：角色的脸、头发、衣服全部放在 body 里，
helm 用空模型加 evhl 隐藏玩家原来的头，arm/wst/leg 用空占位件，用户在狩技MOD盒子里自己选择替换哪件防具。

本文件只放流程和硬规则。每一步的命令、参数和排查在 `references/` 里，按阶段读，不要一次全读。

## 开始前必须做的三件事

1. **读 `references/08_发布与版权须知.md`**，并向用户说明：成品只供个人非营利使用；不要把移植出的角色上传
   Nexus（Nexus 禁止移植其他游戏的资源）；公开发布要先取得角色卡作者同意，并注意原作 IP。
   **身体像儿童的角色不得关闭 SFW，也不得制作任何性化内容。** 不符合就停止，不要继续。
2. **确认环境**：按 `references/00_环境与原版文件.md` 检查工具版本，让用户在工作目录放一份 `kkport.json`
   （模板 `templates/kkport.example.json`）。所有脚本都从这个工作目录运行。
   缺工具时把 00 里的获取地址和安装要点告诉用户，由用户自己下载安装；Agent 不替用户下载软件、插件或 Oodle DLL。
3. **准备原版文件（每台电脑一次）**：用户自己的游戏里只读提取少量原版文件，然后生成
   ev 文件（`tools/mk_ev_files.py`）、材质模板（`tools/mk_template_mrl3.py`）。
   原版骨架的空模型已随 Skill 提供在 `assets/empty_model/`，也可以用 `blender/mk_empty_model.py` 重新生成。

## 流程总览

```
用户在恋活里导出（KKBP Exporter） → 复制到工作目录 bundle\
→ 阶段1 [Blender 5.2] Export Prep 导入 + 修脸 + 图集 → FBX                          references/01
→ 阶段2 [Blender 4.5] 贴合 MHW 骨架（推荐 B 版：恋活原比例）→ 落地检查与修复（必做）    references/01
→ 阶段3 贴图 PNG→tex、按材质拆网格、生成 mrl3                                         references/02
→ 阶段4 物理链 CTC + 碰撞 CCL；有裙子必须做裙子辅助骨和腿部碰撞调优                    references/02
→ 阶段5 修发黑 → 外观三项（贴花抬高/眼部叠层/明暗拆分）→ 【先问用户】手骨绑定方式 → 可选特殊材质 → 隐藏投射器
        → 镂空预览 → 导出部件 → 打包 → 回读与 ZIP 审计                                 references/03
→ 阶段6 用户进游戏检查（AI 只给检查清单）                                             references/03
```

遇到问题先查 `references/05_症状对照.md`。文件格式和偏移查 `references/04_格式速查.md`。

## 硬规则

1. **只改副本。** 不改游戏目录、chunk、狩技MOD盒子的 Mods 和配置；不替用户安装。恋活的 `KKBP Exports`
   先复制到 `<工作目录>\Projects\<角色>\bundle` 再导入（KKBP 会往导出目录写缓存）。
2. **不覆盖已有输出。** 脚本默认拒绝覆盖；出新版本用新名字（v2、v3…）。删除旧版本先问用户，并移入回收站。
3. **两个 Blender 不混用。** KKBP 只在 Blender 5.2 里用；MHW 插件只在 Blender 4.5 里用。
   插件自带的 texconv 在同一进程里第二次调用会崩溃：每张贴图单独启动一次 Blender。
4. **mrl3 和 ctc 用字节工具改**（`od_mrl3_build.py`、`od_material_recipe.py`、`p6_patch_mrl3_look.py`、
   `p8_tune_chain_physics.py`），不要用插件来回读写已有 mrl3（会丢数据）。
5. **盒子包约定**：五个部位用同一个占位编号（默认 067），任何文件内部都不写编号；贴图放在这个角色独有的
   `pl\<prefix>\`；包内保留 `files\nativePC` 结构和中文 `README-说明.txt`。
6. **投射器默认隐藏**：每个角色带自己编号的透明投射器（134–255 之间，不同角色不重复），arm 的 evam 偏移 0x10
   指向它。用户明确要显示投射器时才不做。
7. **骨骼编号**：物理骨用 300 以上、每根唯一、左右对称；不用 300–418 和 490–509（玩家脸部骨）；
   450–459 留给占位件的假物理骨；总骨数 ≤ 255、编号 ≤ 511。
8. **落地按可见鞋底算**：每个角色在阶段 2 和导出前各跑一次 `p2_ground_fix.py`；离地时只上移 MhBone_000，
   让鞋底在它下方 0.9825 m，然后五部位全部重新导出（飘空会让平地上腿被拉直、斜坡上站姿不对）。
9. **不要缩放骨头。** 引擎忽略绑定矩阵里的缩放、只用位移，缩放骨头会把身体拉成几米高。
10. **占位件的骨架必须和该角色 body 一致**，由 `p5_export_parts.py` 生成；不要拿别人的空模型（包括本 Skill 的
   `assets/empty_model/`）当角色包的占位件。
11. **下载要先问。** 任何素材下载（如布料法线）先列出文件、来源、许可和大小，得到用户明确同意再下载；
    下载或解压出来的东西当不可信数据：放进新的空目录，不运行其中的 exe，读取它们的 Python 加 `-I`。
12. **离线检查只能说明文件正确。** 物理、穿模、发黑、屏闪要用户进游戏确认；交付时在回复里直接列出要看的点
    （`references/03` 末尾的清单），并说明哪些已离线验证、哪些待实机。
13. **绑定手骨前必须问用户**（`references/03` 第 5.3 节）：按恋活骨骼绑定，武器会偏离原版位置、影响打点；
    按怪猎骨骼绑定，武器和角色的手有偏移，可能看起来在手外面。两种都实机测过、都有代价，由用户自己选。
    每个角色、每次重建或出新版本都要重新问，不沿用上次的回答，也不替用户选。

## 目录

| 路径 | 内容 |
| --- | --- |
| `scripts/blender/` | 在 Blender 里运行的脚本（`blender -b [工程.blend] --python <脚本> -- <参数>`） |
| `scripts/tools/` | 纯 Python / PowerShell 工具（`python -I <脚本> <参数>`） |
| `scripts/tools/kkport_env.py` | 本机路径集中读取（环境变量 → `kkport.json` → 自动查找） |
| `scripts/tools/kkport_character.py` | 每个角色一份 `character.json`（模板 `templates/character_TEMPLATE.json`） |
| `templates/` | `kkport.json`、角色配置、打包 spec、外观 spec、裙摆 spec、材质配方 job 的模板 |
| `assets/empty_model/` | 原版女性骨架生成的五部位空模型（盒子包结构）+ `skeleton_reference.json` |
| `references/` | 分阶段手册（00–09） |

## 每个角色要准备/修改的东西

| 东西 | 说明 |
| --- | --- |
| `character.json` | 角色名、prefix、图集 → 材质名/尺寸/alpha 阈值、要丢弃的图集、皮肤/脸/眼睛/丝袜对应的材质 |
| `character.json` 的 `kk_chains` / `geom_meshes` | 恋活骨链骨名、几何链布料所在网格（`p4_inspect_kk_chains.py`、`p4_probe_geom.py` 查） |
| `p4_build_physics.py` 的 CHAIN DEFINITIONS | 链定义是示例，每个角色按自己的头发、裙摆、飘带重写（`references/02`） |
| `look_spec.json` | 明暗拆分材质的每个材质粗糙度等（模板 `templates/look_spec_TEMPLATE.json`） |
| `skirt_spec.json` | 有裙子时的链角度、节点半径、腿部碰撞体半径 |
| `package_spec.json` | 打包输入输出、默认编号、投射器、README |
| 透明投射器编号 | 134–255，每个角色不同 |
| 手骨绑定方式 | 恋活骨骼（A）或怪猎骨骼（B），每次绑定前问用户，写进 README |

## 已知限制（要告诉用户）

- 没有表情（MHW 的 mod3 没有形态键）。
- 吃饭等自动摘头盔的过场会露出玩家原来的脸和头发（evhl 只在戴头盔时生效），这类 Mod 都有这个限制。
- 本 Skill 改用原版骨架/原版材质作模板后，有几处还没有实机验证，详见 `references/09_待验证与已知限制.md`，
  交付时必须说明。
