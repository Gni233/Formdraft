# 从委托到交付

在仓库根运行，示例用 `work/one`。所有 `--work` 都指向同一题。记录中的图像路径一律相对此目录。将示例中的身份、问题、数字、授权与判断换成本题实际情况。原件、图板、模型与收据都只留本地。每一步之后运行 `next`，并行时指定专项。目录不存在时它先提示立项。

## 1　建题、调度和读图

```sh
python -X utf8 cw.py next --work work/one
python -X utf8 cw.py start --work work/one --brief "用户完整原话" --ref front.png --ref turn.png --rights "委托人提供，限本题本地使用"
python -X utf8 cw.py team --work work/one --lead 主控 --reviewer 独立复核
```

纯文字题去掉 `--ref` 和 `--rights`。`team` 记录实际分工，不会启动代理。主控通过获准的执行环境调度。至少一个专业制作者在主控外实际认领，独立复核者不兼任制作。只有真实单席限制才用 `--solo-reason "实际限制"` 替代 `--reviewer`。单席必须如实标明没有独立复核。

- 主控和另一位观察者各自读原图、委托与使用条件，保存 `observations/first.md`、`observations/second.md`，完成后再交换。单席第二次从小处向全身回读。首读先于样图与提示清单。
- 先明确交付距离、可编辑部位、换装、表情、姿态与动力学。分清画面与角色左右、原镜头和替代镜头、造型与遮挡。文字题先提出有区分度的设计，再给可量的原画和侧向假设。
- 参考和设计稿可追加登记。`role` 可为 `design`、`research`、`supplement` 或 `generated`。生成稿需记传给工具的实际输入和偏差。若确实只用了文字，改用 `--text-only-reason`。用原参考纠正被改动的标识、发区、穿插和衣体比例。不得擅自向外部服务传图。

```sh
python -X utf8 cw.py add-source --work work/one --ref design.png --role design --origin "本题自行绘制的正侧稿" --rights "本题自有"
python -X utf8 cw.py add-source --work work/one --ref option.png --role generated --origin "获准的构图探索" --rights "本题本地使用" --conditioned-on inputs/ref-0.png --difference "袖口位置有偏移，按原图重取"
python -X utf8 cw.py plan --work work/one --extra "instrument=乐器背带如何从肩后过衣到胸前扣环"
python -X utf8 cw.py study
python -X utf8 cw.py study eye.upperlash
```

没有该附件时省略 `--extra`。可重复传入，按原题补充目录外物件，角、翼、尾、徽记等只做关键词提示。`plan` 生成 `plan.json` 与每个专项的 `observations/专项.json`。主控维护公用文件，各席独立编辑本专项，合入 `review.json` 时由主控依次写入。只在用户明确限制范围时，把对应的 `scope` 项换成 `{"exclude":"实际理由","brief_constraint":"原委托中限制范围的完整短句"}`。缺图、时间成本和制作难度不能用来排除项目。

## 2　看示例、做本题测绘、冻结首造

```sh
python -X utf8 cw.py next whole --work work/one
python -X utf8 cw.py claim whole --by 形体席 --work work/one
python -X utf8 cw.py examples whole
```

按 `open_images` 先看[图册](examples/plates/README.md)中的主图，再看能排除另一解释的辅图。打开 PNG 看到实际像素。将图中观察方法落实到本题的构造动作，不能按样例的比例改自己的角色。`next` 同时给出子项的构造、接合与复查问题。查 [专项方法](SKILL.md)，结合当前获准的原件、作者工序与实际测量选结构。

### 计划里的一个专项

| `plan.json → scope → 专项` | 如何填写 |
|---|---|
| `feature`、`basis`、`source` | 形态目标、依据类型和实际来源。用 `observed`、`inferred`、`designed`、`unknown` 区分观察、推断、自设和未知。观察另加 `ref` 指向登记图。 |
| `guide` | 保留 `auto` 由工具从实测坐标生成图层，或另附本题独立标线图的相对路径。 |
| `construction`、`protect` | 写要动的控制、方向、连接与不可连带移动的区域。 |
| `challenge`、`rollback` | 写能推翻本判断的另一视角、光照或动作，给出具体退回条件。 |

### 专项的测绘记录

`observations/专项.json` 中，`view` 写镜头、姿态、遮挡，`scale` 写对齐锚点、单位和误差来源，`detail` 指向本题专门的局部证据图。每个 `focus` 子项保留原问题，填 `source`、`path`、`feature`、`control`，分别记录登记图、原图像素坐标、可见形态及实际构造动作。用 `inputs/ref-0.png` 这样的路径，左上为原点，向右和向下为正。每个对象必须有自己的路径，不能复制另一项的读数。确实不存在的子项保留 `source` 并说明 `absent`，看不见的结构须另作设计与验证。每个图层必须能对应到本题的新证据。

**路径跟着形态走。** 分离锚点用 `kind: points`，至少三个不同点。曲线用 `kind: curve`，至少两段各有中间采样，按弧线顺序覆盖起点、极值与终点。颊颏、唇线、上睫线等默认为曲线。遮挡处拆开另记，不得穿过遮挡直连。仅余分散点时注明 `occlusion`。图板报告的 `omit_error_px` 指去掉一点后它与相邻弦的最大距离，帮助找到不能略过的弯折，不能证明真实边界已贴准。

以下是一个字段片段，只说明数据接口。只保留本题的实测数值。`method` 选一个最能改变决定的 `focus` 作为本轮同点复测的主项，其他子项仍须逐项交证。`plate` 为示例图文件名去掉扩展名。

```json
{
  "method": {
    "plate": "copper-eye",
    "focus": "eye.upperlash",
    "application": "把外尾抬升和鼻侧减薄分开控制，保护眼裂内缘",
    "axis": [[72,110],[226,110]],
    "landmarks": ["外尾","外侧根","弧顶","内侧过渡","内端"],
    "uncertainty_px": 1.5
  },
  "focus": {
    "eye.upperlash": {
      "source": "inputs/ref-0.png",
      "kind": "curve",
      "path": [[60,99],[82,93],[110,89],[139,94],[155,107]],
      "feature": "外端分两束，弧顶偏外",
      "control": "将外尾束的两个末端控制柄分开，并保持内眦锚点"
    }
  }
}
```

- **整角 whole**　将 `width_source`、`alignment`、`tolerance_percent` 设为登记图、对齐依据和事先确定的百分比容限。`widths.height` 用可复找的高度，`shoulder`、`waist`、`lower` 为肩袖、腰身、髋或下段三带，每带按 y 递增给 `[y,左界,右界]`。至少三条不同高度，建议连续取样，存可见层中位宽。先分开袖与腰，不能把臂展当躯干。限头部等局部委托且已按原文排除身体时，可以用 `levels` 给三个字段另命名，并在 `level_constraint` 引用原话。禁止编造不可见的全身数据。
- **手部 hands**　按角色本人 L、R 记录 `orientation`，分清可见面、桡侧、掌向与手势。读[手部锚点说明](dev/hand-anchors.md)。衣袖遮挡的手臂须从前臂连续追到腕口。拇根、四指弯向与指甲要彼此支持。
- **特殊件**　把每个影响识别的孔洞、分支、扣眼、缝边、挂点等写为额外 `focus` 项。画出层序与背面固定方式。逐项说明哪些为设计假设。

```sh
python -X utf8 cw.py map whole --work work/one
python -X utf8 cw.py submit-survey whole --by 形体席 --work work/one
python -X utf8 cw.py next --work work/one
python -X utf8 cw.py prepare --work work/one
```

每项重复认领、测绘和提交。`map` 在 `evidence/maps/` 生成离线 HTML，原图、样点、三带和图层可独立查看。点击局部重定中心，滑块同步放大。使用本地受信任的查看器，默认不主动打开外部浏览器。没有 HTML 预览时，亲看原图和带标线的独立图、逐站检查数值，说明哪些交互未复看。图板内含私人图像，禁止上传。

`prepare` 前主控亲看实际图板，先从整角缩到局部，再回到使用尺寸。修改输入、测绘或控制后重交受影响项。`prepare` 固定本题来源、分工、方案和每项测绘摘要，生成 `review.json`。冻结后若发现原依据错误，保留本版，另起修订目录。普通模型返工可在同一题内另存版本并更新交付文件。

## 3　制作、同点复测和交付

按冻结的构造动作做可逆修改。保存未压缩的 `output/character.blend`，导出同一角色的自包含 `output/character.glb`，保留实际蒙皮与表情目标。`inspect-model` 只读当前场景中普通浮点坐标的图元，暂不支持压缩或稀疏的 POSITION。原生脚本、素材和交付模型留在本题目录。

```sh
python -X utf8 cw.py inspect-model --work work/one
python -X utf8 cw.py measure whole --work work/one
python -X utf8 cw.py measure hands --work work/one
python -X utf8 cw.py map eyes --compare --work work/one
```

第一条生成 `evidence/model.json`。其他命令在相应实测字段写好后可随时运行，无需先判采用。每个 `review.json → items → 专项` 应包含以下内容。

- `before`、`after`、`other_view` 分别指向改前、改后和反证视角的独立图像。`remeasure.before` 和 `remeasure.after` 分别填写各图原坐标的 `axis` 与 `path`，锚点方向和复测点次序必须与最初一致。工具只平移、转动、等比缩放，不能消除透视、表情和姿态差异。比较页给出叠线、逐点偏差、距离变化及偏离更远的点。转面或遮挡导致点不对应时先改用可比镜头。
- `answers` 逐项沿用原来的 `control`，填写实测 `result` 和改后局部 `proof`。`response` 写变化，`protection` 写保护区复测，`challenge_result` 写反证视角，`rollback_result` 回答退回条件，`limit` 写限制。`decision` 可为 `adopt`、`revert`、`unresolved`。后两种须继续处理，不能报完整候选。若退回后决定用原版，按最终采用的实物重新比较。
- 整角另填 `width_render`、`after_widths`，保持同尺度同层。对超出原容限和上下反向的变化写 `width_explanation`，复核人判断是否应退回。手部提交两手的锚点及掌、背、轻屈，见[字段表](dev/hand-anchors.md)。
- 把原生冷开、交换件重读、整角使用尺寸与局部复核、换装与未决项写进 `evidence/inspection.md`。需要表情时在 `evidence/expressions.md` 写控制映射、半程、互斥、组合、实测和复位。专业复核者先打开图板，再签署可追溯的观察结果。

有用户反馈时立即记录，不必等到交付。`flag` 使该专项的旧复核失效。用本版同子项证据复核后，`resolve` 引用 `answers` 中的同一个 `proof`。没有问题无需运行这两条。

```sh
python -X utf8 cw.py flag hands --focus body.palm --by 主控 --finding "用户指出左手掌面与拇指顺序矛盾" --work work/one
python -X utf8 cw.py map hands --compare --work work/one
python -X utf8 cw.py review-part hands --by 独立复核 --finding "本题实际观察、反证和限制" --work work/one
python -X utf8 cw.py resolve hands --issue 问题编号 --by 独立复核 --proof evidence/palm.png --finding "该手的改后证据与原问题如何对应" --work work/one
```

每个专项都要 `review-part`。若未看过本版比较页，命令会先生成页面并停在待复核。查清问题后继续。改模型要重新 `inspect-model` 并按新版本复核。

```sh
python -X utf8 cw.py check --work work/one
python -X utf8 cw.py finish --by 主控 --finding "本版真实适用边界和未验证项" --work work/one
python -X utf8 cw.py status --json --work work/one
```

**宿主接入**　每次准备宣布完成时，从可信仓库执行最后一条，读取标准输出 JSON 和退出码。0 且 `can_finish=true` 才表示本版记录齐备的候选。3 表示仍有待办，按 `action` 和 `part` 继续。2 表示输入或文件阻塞，核对 `reason`。不能只读旧的 `candidate.json`。用户要求停时立即停。仅技术受阻时，保留可交部分、真实限制和下一步。检查不能证明外部 AI 实际读图、文件对应正确、艺术质量已通过或用户已验收。


### 4　可选演示

有表演需求且用户未拒绝时，先运行 `python cw.py notice --work work/one`，**将提示发到用户可见的对话**。说明将启动本地预览、可以随时说停。终端输出本身不能算已告知。无需等一次“同意”。用户已拒绝就直接执行 stop。

```sh
python cw.py demo --work work/one --notified
```

可用 `--godot` 指定已安装的 Godot 4 可执行文件，或设置 GODOT。只对已审阅的本地资源运行。预览取第一个骨架，识别 chest、head、spine、upper_arm.L/R，次级骨用 Hair、skirt.、pendant. 前缀。适配其他绑定先核对骨名、局部轴与蒙皮。拖动旋转、滚轮缩放，Space 暂停主动作，A/D 调姿，L 转灯，P 开关弹簧，R 复位，Esc 退出。弹簧近似随动不含布料碰撞。未匹配时不得声称实时效果可用。

**用户一说停，立刻执行** `python cw.py stop --work work/one`。仅本题预览读取该停止标记并退出，标记保留，拒绝后续自动启动。不要关闭其他项目或改用浏览器继续演示。未拒绝但没有引擎时可提供离线工作台，明确区分已有动画回放和实时模拟。
