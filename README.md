# mhw-koikatsu-port

一个给 AI Agent（Claude Code 等支持 Agent Skills 的工具）用的 Skill：把恋活（Koikatsu）角色经 KKBP 导出后，做成 Monster Hunter: World 的女性防具 Mod（狩技MOD盒子格式）。

## 安装

把整个 `mhw-koikatsu-port` 文件夹放进 Agent 的 skills 目录。例如 Claude Code 放在 `~/.claude/skills/` 或项目的 `.claude/skills/` 下。然后对 Agent 说“把这个恋活角色做成 MHW Mod”即可。

## 你需要自己准备

全部不随本 Skill 分发，需要从各自的官方渠道获取。括号里是实测版本。

- Windows 10/11 64 位
- 正版 Monster Hunter: World（Iceborne）
- Blender 4.5 LTS（4.5.14）+ [MHW Model Editor](https://github.com/chikichikibangbang/MHW_Model_Editor) 插件（0.12）
- Blender 5.2（5.2.6）+ [KKBP](https://github.com/kkbp-dev/kkbp)（2026.12.15）
  - Blender 5.2 里还要装 Pillow（用 KKBP 偏好设置里的按钮装），并能启用 Blender 自带的 Rigify
  - 恋活里的导出插件和 Blender 插件必须同一版本
- 恋活本体 + BepInEx 5 + KKAPI（BepInEx 5.4.22、KKAPI 1.42.1.1）
- [MHWNoChunk](https://github.com/zhangtaoxinzi/MHWNoChunk)（3.0.1）+ Oodle 解压库，用 Windows PowerShell 5.1 运行提取脚本
- Python 3.10+（3.12），装好 Pillow、numpy：`python -m pip install pillow numpy`
- 狩技MOD盒子 2.x
- 磁盘空间：每个角色一般 0.5–3 GB，建议留 10 GB 以上

安装步骤和注意事项见 `references/00_环境与原版文件.md`。

## 内容

| 路径 | 内容 |
| --- | --- |
| `SKILL.md` | Agent 读的入口：流程和硬规则 |
| `references/` | 分阶段手册、格式速查、症状对照、材质配方、发布须知、待验证事项 |
| `scripts/` | Blender 脚本和纯 Python 工具 |
| `templates/` | 配置和 spec 模板 |
| `assets/empty_model/` | 用原版骨架生成的五部位空模型和骨骼参考 |

## 请先读

- `references/08_发布与版权须知.md`：成品只供个人非营利使用；移植角色不能上传 Nexus；身体像儿童的角色必须开 SFW，并禁止性化。
- `references/09_待验证与已知限制.md`：改用原版文件后各项的实机验证状态和已知限制。

## 许可

脚本 GPL-3.0-or-later，文档 CC BY-SA 4.0。第三方说明和免责声明见 `NOTICE.md`。
