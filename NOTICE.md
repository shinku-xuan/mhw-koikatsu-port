# NOTICE

## 许可

- `scripts/` 下的全部脚本：GNU General Public License v3.0 or later（全文见 `LICENSE`）。这些脚本调用并依赖 MHW Model Editor（GPL-3.0），所以一同采用 GPL。
- `SKILL.md`、`references/`、`templates/`、`assets/empty_model/README-说明.txt`：Creative Commons Attribution-ShareAlike 4.0 International（CC BY-SA 4.0，https://creativecommons.org/licenses/by-sa/4.0/）。
- `assets/empty_model/` 的二进制文件：由 `scripts/blender/mk_empty_model.py` 从原版骨架生成，详见下文“原版数据”。

## 依赖的第三方软件（均不随本 Skill 分发）

| 软件 | 许可 | 获取 |
| --- | --- | --- |
| MHW Model Editor（Blender 插件） | GPL-3.0 | https://github.com/chikichikibangbang/MHW_Model_Editor |
| KKBP | MIT | https://github.com/kkbp-dev/kkbp |
| MHWNoChunk | 见其仓库 | https://github.com/zhangtaoxinzi/MHWNoChunk（Oodle 库按其说明自行获取） |
| Blender | GPL | https://www.blender.org |
| Pillow、numpy | 各自的开源许可 | PyPI |

## 可选下载素材

`scripts/tools/fetch_recipe_textures.py` 只有在用户同意后才会下载：

- Poly Haven “Crepe Satin”（colormass / Rico Cilliers）：CC0 1.0
- Poly Haven “Leather Red 03”（Rob Tuytel）：CC0 1.0

来源：https://polyhaven.com。下载后的来源记录写在输出目录的 `sources.json`。

## 原版数据

本 Skill 不包含 Monster Hunter: World 的原版网格、贴图或完整文件。`assets/empty_model/` 只保留了从原版女性防具骨架读出的骨骼位置和层级；每个部位只有一个 0.5 mm 的三角形；材质只保留原版 PL_Mt 的参数结构，贴图路径指向游戏自带的空贴图。ev 文件、材质模板等其他原版派生文件，由用户用自己的正版游戏在本机生成。

Monster Hunter 和 Monster Hunter: World 是 CAPCOM CO., LTD. 的商标。Koikatsu（コイカツ！）是 ILLUSION 的作品。本项目是非官方的爱好者工具，与 Capcom、Illusion 均无关联，也未获得它们的认可。

## 免责声明

本 Skill 按“原样”提供，不附带任何担保。请只把它用于你有权使用的角色数据和游戏，并遵守相关平台条款（见 `references/08_发布与版权须知.md`）。用本工具做出的 Mod 由制作者自己负责。

## AI 使用声明

本 Skill 的脚本和文档是在 AI Agent 辅助下编写、整理的，并由人工在实际项目中验证。验证范围和尚未验证的项目见 `references/09_待验证与已知限制.md`。
