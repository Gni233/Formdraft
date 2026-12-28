# 从委托到交付

在仓库根执行，以下以 `work/one` 表示一题。原件及输出都留在本机。将 `python` 换成已安装依赖的虚拟环境解释器。模板需要由执行者按题填写。

### 1　接题和初读

```sh
python -X utf8 cw.py start --work work/one --brief "用户原话" --ref front.png --ref turn.png --rights "委托人提供，仅限本地制作"
```

文字题省去 `--ref` 和 `--rights`。先写 `observations/first.md`，独立描述人物整体、姿态、衣物层次、主次、歧义和可能缺件。文字题保留至少两种有明显轮廓差别的设计和选择依据。参考题记录各图角色、姿态、镜头与屏幕左右。

```sh
python -X utf8 cw.py plan --work work/one
python -X utf8 cw.py study
python -X utf8 cw.py study garment
```

### 2　将测绘接进第一版

先看 [专项方法](SKILL.md)。把辅助线图放入 `observations/`。至少留整角比例、整脸五官和脸型、分区接合与材质特写。原参考与绘线分存，注明锚点、归一尺度、遮挡、判断区间。文本方案用自己的设计图。每个 `plan.json` 的 `scope` 项都要写实。可增设附件、特殊结构等项。

| 字段 | 填什么 |
|---|---|
| feature | 当前对象的可见形态或目标变化 |
| basis | observed、inferred、designed、unknown 分别为观察、推断、自设、未知。观察需加 ref，填 brief.json 中的输入相对路径 |
| source | 依据、视角与不确定范围。推断说明替代解释 |
| guide | 本题目录下标线图的相对路径，如 observations/jaw.png |
| construction | 要改的真实作者字段、曲线控制柄或建模步骤，具体到位置与方向 |
| protect | 不应随之改变的锚点、区域或效果 |
| challenge | 最能暴露错误的另一角度、状态或灯光 |
| rollback | 出现什么就退回，以及下一种构造选择 |

仅用户范围明确不含的项目可写 `{"exclude":"理由","brief_constraint":"原委托中的限制"}`。不可因没有参考、时间不足或困难而排除。可见细节不明时给设计假设、研究依据和验证计划。

```sh
python -X utf8 cw.py prepare --work work/one
```

此步记录输入与测绘摘要，生成 `review.json`。先确认各条如何决定构造，再进入 Blender。保留独立版本和可逆操作。若发现首读或构造依据有误，保留旧版本并另起修订目录。

### 3　制作与复测

主体网格、材质、灯光、骨架和驱动保留在 `output/character.blend`，保存时关闭压缩。导出同一角色的自包含 `output/character.glb`，包括权重和可动表情。按原制作尺度出参考、改前、改后三列图及反证视角。保留每次修改的可编辑文件。换装时复看身体和相邻件。

逐项填 `review.json`。`before`、`after`、`other_view` 为三张实际图片的相对路径。`response` 写重测变化与单位，`protection` 写保护区复测，`decision` 可用 adopt、revert 或 unresolved，`limit` 写适用边界。另在 `evidence/inspection.md` 记录原生冷开、输出模型重读、整角成片、三列图路径、近看及缩小后结论和未决项。`evidence/expressions.md` 记录控制到形态键映射、中间值、矛盾组合和复位。缺件明确交部分结果。

```sh
python -X utf8 cw.py check --work work/one
```

该命令检查主要文件与图像、计划一致性、GLB 网格及适用时的蒙皮和形态键声明，写出 `evidence-index.json`。它无法证明图片与模型对应、驱动确实变形、受力正确或造型达到要求。交付前亲看原生场景、导出件和图，指明差异。

### 4　可选演示

有表演需求且用户未拒绝时，先运行 `python cw.py notice --work work/one`，**将提示发到用户可见的对话**。说明将启动本地预览、可以随时说停。终端输出本身不能算已告知。无需等一次“同意”。用户已拒绝就直接执行 stop。

```sh
python cw.py demo --work work/one --notified
```

可用 `--godot` 指定已安装的 Godot 4 可执行文件，或设置 GODOT。只对已审阅的本地资源运行。预览取第一个骨架，识别 chest、head、spine、upper_arm.L/R，次级骨用 Hair、skirt.、pendant. 前缀。适配其他绑定先核对骨名、局部轴与蒙皮。拖动旋转、滚轮缩放，Space 暂停主动作，A/D 调姿，L 转灯，P 开关弹簧，R 复位，Esc 退出。弹簧近似随动不含布料碰撞。未匹配时不得声称实时效果可用。

**用户一说停，立刻执行** `python cw.py stop --work work/one`。仅本题预览读取该停止标记并退出，标记保留，拒绝后续自动启动。不要关闭其他项目或改用浏览器继续演示。未拒绝但没有引擎时可提供离线工作台，明确区分已有动画回放和实时模拟。
