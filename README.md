# Formdraft · 形稿

给 AI 和角色作者共用的三维角色建模工作流。从文字或获准使用的参考图出发，把造型判断落实到可修改的 Blender 工程，再用同一角色、不同视角检查结果。写实和风格化角色分别选结构。

**给自己的 AI**　打开 [AGENTS.md](AGENTS.md) 和 [SKILL.md](SKILL.md)，把委托放在下面这段话后面。

> 请按 Formdraft 完成角色。先独立读题，查相应的专业条目，画辅助线，再把形态判断接进第一版。保留能继续修改的工程、对照图和未解决的部分。演示前告诉我，我可以随时叫停。

| 入口 | 用途 |
|---|---|
| [制作流程](PROCESS.md) | 接题、测绘、首造、复测、交付与演示 |
| [专业条目](dev/parts) · [选型与退回条件](dev/study_decisions.tsv) | 按组成、形态、制作、接合和验收检索 11 组共 240 项 |
| [原生样例](examples/build.py) · [表情控制](examples/head/signals.py) | 原创银杏记录员，分开的身体、发、服装与面部构造代码 |
| [离线工作台](workbench/Character-Workbench.html) | 克隆后在本地打开单文件 HTML，拖入自己的 GLB。支持测绘、版本比较、骨架、表情和已有动画 |
| [实时预览](live/desk.gd) | 可选 Godot 4 预览，骨骼摆动和阻尼弹簧，支持按题停止 |

### 起步

用 Python 3.11 或 3.12。阅读和查询只需标准库。制作请在隔离环境中安装 [数值和看图依赖](requirements.txt)，使用 Blender 4.5。预览可选 Godot 4。不要把未获准公开的文件提交到仓库。

```sh
python -m venv .venv
# Windows PowerShell 先运行 .\.venv\Scripts\Activate.ps1，Unix 先运行 source .venv/bin/activate
python -m pip install -r requirements.txt
python -X utf8 cw.py study 眼睑
python -X utf8 cw.py start --work work/one --brief "为植物园设计一位成年记录员，短发，衣服可换"
```

只想研究原生构造，可在干净进程生成独立样例。输出目录必须尚不存在。

```sh
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P examples/build.py -- work/study
```

**当前是研究预览版。** 这是作者工具集，需要 AI 或建模师完成新造型。各部件分别有制作记录，公开版整角拼装、导出、跨工具预览尚未联合验证。样例短靴未完成，耳发、领肩和包带可能相交，斜侧笑口及圆唇区分仍需调整。实时预览依赖匹配的骨名和权重，未提供碰撞保证。交付检查能发现部分缺件，不能判定艺术质量或阻止刻意伪造。

### For agents and artists

Read [AGENTS.md](AGENTS.md), [SKILL.md](SKILL.md) and [PROCESS.md](PROCESS.md). Use UTF-8. Keep original inputs private. Build a new character from the brief, document evidence and uncertainties, deliver editable sources, and announce the optional preview before launch. Respect a stop request immediately. This is an early, unvalidated integration. See [license](LICENSE) and [third-party notices](NOTICE.md).
