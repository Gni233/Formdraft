# Formdraft · 形稿

**只有程序签发完成章，并把章随作品发给用户，才算做完。无章一律是在制品。** 只用当前工件的 `python -X utf8 cw.py deliver --work work/one --json` 取件。退出码为 0 且 `can_deliver=true` 时，必须把 `attachments` 中的完成章原图直接展示，并附同编号交付包。停止、咨询及按用户要求查看的在制图不算完成。

**建前、复测两次都必须把合格测绘图逐张展示在用户会话。** 用 `show-maps --phase survey` 和 `show-maps --phase compare` 取齐 `required_images`，可分批发。先发图，再据实 `record-show`，无需用户回复。只给路径、缩略拼图、HTML 或写“已测绘”都不算。

**两遍独立观察后，每个专项先运行 `coverage 专项`。** 按[各尺度测绘](COVERAGE.md)分别查区域、接合、微形和整角观感。建前对照[眼位与平行线](EYES.md)、[睑缘直弯](LIDS.md)、[外眦、口缘与牙弓](FACIAL.md)、[颊颌肤缘](CHEEKS.md)、[侧视前缘与额发截面](PROFILES.md)和[分束收梢](HAIR.md)。再看[描线](LINEWORK.md)与[分区颜色](DISPLAY.md)。看不到的范围注明未知，另做设计或核实。

**先看无标线整角，后看读数。** 检查原生灰模和截面。导出后按[独立首看](FIRST_LOOK.md)做 `review-look`，从原图追丢失处，再从实物查多线和错形。随后同点复测，重开交换件，缩回用户观看尺寸。

给 AI 和角色作者共用的三维角色建模工作流。从文字或获准使用的参考图出发，把造型判断落实到可修改的 Blender 工程，再用同一角色、不同视角检查结果。写实和风格化角色分别选结构。

**给自己的 AI**　打开 [AGENTS.md](AGENTS.md) 和 [SKILL.md](SKILL.md)，把委托放在下面这段话后面。

> 请按 Formdraft 和原委托完成新角色。先执行 cw.py next，按可用权限组织制作与独立复核。两遍独立读题后，逐项打开原创测绘图册，用本题图实测再首造。做完可编辑工程、同尺度复测和原生重读。建前和复测都把测绘图直接发到本会话。按 next 继续处理未完项，完成时附程序签发的原图章及同编号交付包。演示前先告诉我，我可以随时叫停。

| 入口 | 用途 |
|---|---|
| [给执行 AI 的原创图册](examples/plates/README.md) | 全身、脸型、睫线、头发、服装、掌背和动态等 16 张图，区分实作与构造示意 |
| [五张可重跑的局部练习](examples/plates/README.md#practice) | 比较外睫收笔、笑口与齿白、发冠复线、侧面前缘和额发层间空隙。`plan` 生成，`next 专项` 按需带出 |
| [制作流程](PROCESS.md) | 接题、测绘、首造、复测、交付与演示 |
| [专业条目](dev/parts) · [选型与退回条件](dev/study_decisions.tsv) | 按组成、形态、制作、接合和验收检索 11 组共 244 项 |
| [独立首看](FIRST_LOOK.md) · [眼口](FACIAL.md) · [侧视与额发](PROFILES.md) | 辨认丢失的笔画、实物多线和投影相近的不同结构 |
| [按需动作](MOTION.md) | 动捕选源、骨架重定向和步态换撑 |
| [原生样例](examples/build.py) · [表情控制](examples/head/signals.py) | 原创银杏记录员，分开的身体、发、服装与面部构造代码 |
| [离线工作台](workbench/Character-Workbench.html) | 克隆后在本地打开单文件 HTML，拖入自己的 GLB。支持测绘、版本比较、骨架、表情和已有动画 |
| [实时预览](live/desk.gd) | 可选 Godot 4 预览，骨骼摆动和阻尼弹簧，支持按题停止 |

### 起步

当前为协议 6。为新题使用空目录。旧工件保留原协议和仓库版本，复用时另开修订并重新采集新要求的证据。

用 Python 3.11 或 3.12。阅读和查询只需标准库。制作请在隔离环境中安装 [数值和看图依赖](requirements.txt)，使用 Blender 4.5。预览可选 Godot 4。不要把未获准公开的文件提交到仓库。

```sh
python -m venv .venv
# Windows PowerShell 先运行 .\.venv\Scripts\Activate.ps1，Unix 先运行 source .venv/bin/activate
python -m pip install -r requirements.txt
python -X utf8 cw.py next --work work/one
python -X utf8 cw.py start --work work/one --brief "为植物园设计一位成年记录员，短发，衣服可换"
```

创建目录后按 [制作流程](PROCESS.md) 组织人手、独立读图、认领专项。`python -X utf8 cw.py examples hands` 可单独查掌背示例。`map` 在工件内生成带图层的离线测绘页，`inspect-model` 后复核人先做 `review-look`。`map 专项 --compare` 用两点配准、独立第三点校验，再逐站对照参考、改前和改后。`status` 只诊断进度。只有 `deliver --json` 出件，用户可用 `verify-package --bundle <交付包>` 核对包内一致性。

只想研究原生构造，可在干净进程生成独立样例。输出目录必须尚不存在。

```sh
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P examples/build.py -- work/study
```

**当前是研究预览版。** 这是作者工具集，需要 AI 或建模师完成新造型。各部件分别有制作记录，公开版整角拼装、导出、跨工具预览尚未联合验证。样例短靴未完成，耳发、领肩和包带可能相交，斜侧笑口及圆唇区分仍需调整。实时预览依赖匹配的骨名和权重，未提供碰撞保证。交付检查能发现部分缺件，不能判定艺术质量或阻止刻意伪造。

### For agents and artists

Read [AGENTS.md](AGENTS.md), [SKILL.md](SKILL.md) and [PROCESS.md](PROCESS.md). After two independent observations, open the [original annotated examples](examples/plates/README.md) returned by `next`. Post all measured plates in the user conversation before building and again after comparison. Review the unmarked [first look](FIRST_LOOK.md) with `review-look` before scoring. Only a fresh `deliver --json` exiting 0 with `can_deliver=true` authorizes sending both the visible seal and its matching archive. Use UTF-8. Keep original inputs private. Build a new character from the brief, document evidence and uncertainties, deliver editable sources, and announce the optional preview before launch. Respect a stop request immediately. This is an early, unvalidated integration. See [license](LICENSE) and [third-party notices](NOTICE.md).
