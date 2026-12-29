# 从委托到交付

**只有程序签发完成章，并把章随作品发给用户，才算做完。无章一律是在制品。** 只用当前工件的 `python -X utf8 cw.py deliver --work work/one --json` 取件。退出码为 0 且 `can_deliver=true` 时，必须把 `attachments` 中的完成章原图直接展示，并附同编号交付包。停止、咨询及按用户要求查看的在制图不算完成。

**建前、复测两次都必须把合格测绘图逐张展示在用户会话。** 用 `show-maps --phase survey` 和 `show-maps --phase compare` 取齐 `required_images`，可分批发。先发图，再据实 `record-show`，无需用户回复。只给路径、缩略拼图、HTML 或写“已测绘”都不算。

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

`next 专项` 如返回 `practice`，打开对应的[构造练习](examples/plates/README.md#practice)。先辨认哪一笔、哪一段走向或哪一层空间改变，再查读数能不能描述这件事。迁移到本题时明确这套量法的适用范围、另一个可能成因和排除它所需的视角。练习图及其读数都不能作为本题证据。

### 计划里的一个专项

| `plan.json → scope → 专项` | 如何填写 |
|---|---|
| `feature`、`basis`、`source` | 形态目标、依据类型和实际来源。用 `observed`、`inferred`、`designed`、`unknown` 区分观察、推断、自设和未知。观察另加 `ref` 指向登记图。 |
| `guide` | 保留 `auto` 由工具从实测坐标生成图层，或另附本题独立标线图的相对路径。 |
| `construction`、`protect` | 写要动的控制、方向、连接与不可连带移动的区域。 |
| `challenge`、`rollback` | 写能推翻本判断的另一视角、光照或动作，给出具体退回条件。 |

### 先把对象、尺度和可见边分开

`plan` 创建协议 6 的空记录。主控用 `python -X utf8 cw.py coverage --work work/one` 检查各组的测点、来源和未分配条目。每个专项在测绘前先运行 `python -X utf8 cw.py coverage 专项 --work work/one`。按[全范围检查](COVERAGE.md)给尚未分配的知识条目找真实位置，区域、接合、微形各选主站和同图邻点 `near`，另在实际展示尺寸复看。整角另框 `coverage.frame`。只写主形的轮廓不足以冻结方案。下列项目会改变首造，先读再定结构。

| 工件 | 建前要完成的决定 | 实物复测 |
|---|---|---|
| `whole` | [描线](LINEWORK.md)的原图可见站、禁画区、原生与交换件载体 | 原画、最终原生图、重开 GLB 各量两侧半高宽和较弱对比 |
| `whole` | [分区颜色](DISPLAY.md)的底色、顶点色、自发光与贴图 | 在 `display` 填同机位实拍、各材质区坐标与实际结论。没有描线也要查重开显示 |
| `face` | [可见肤缘](CHEEKS.md)与墨带外缘分层，左右分别标入口和出口 | 先查裸头四角与横切，再对照短转向和颏端 |
| `eyes` | [独立头轴与正脸网格](EYES.md)，[四条睑缘](LIDS.md)各自的直、弯、断点 | 读真实网格三对锚点，再由高清正面独立复核 |
| `hair` | [分束](HAIR.md)区分主束、独立末梢、回钩、亮暗线和透空 | 三面复找原编号，侧后看遮挡，成片看分界与并束 |
| 其余和新增专项 | 全部可见构件落到测线、支承和控制，说明未知处 | 对回同一层同一站，另查反证角、连接和展示尺寸 |

### 专项的测绘记录

`observations/专项.json` 中，`view` 写镜头、姿态、遮挡，`scale` 写对齐锚点、单位和误差来源，`detail` 指向本题专门的局部证据图。每个 `focus` 子项保留原问题，填 `source`、`path`、`feature`、`control`，分别记录登记图、原图像素坐标、可见形态及实际构造动作。用 `inputs/ref-0.png` 这样的路径，左上为原点，向右和向下为正。每个对象必须有自己的路径，不能复制另一项的读数。先做[九站比较练习](COMPARE.md)，弄清误差方向和归因。确实不存在的子项保留 `source` 并说明 `absent`，看不见的结构须另作设计与验证。每个图层必须能对应到本题的新证据。

**路径跟着形态走。** 分离锚点用 `kind: points`，至少三个不同点。曲线用 `kind: curve`，至少两段各有中间采样，按弧线顺序覆盖起点、极值与终点。颊颏、唇线、上睫线等默认为曲线。遮挡处拆开另记，不得穿过遮挡直连。仅余分散点时注明 `occlusion`。图板报告的 `omit_error_px` 指去掉一点后它与相邻弦的最大距离，帮助找到不能略过的弯折，不能证明真实边界已贴准。

下方是上睫外缘的独立标尺示例。完整眼部专项仍以 `eye.axis` 为主项，睫毛这组配准值可放入 `eye.upperlash.registration`，站名放在 `eye.upperlash.landmarks`。只保留本题的实测数值。`method` 选一个最能改变决定的 `focus` 作为主项，全部可见子项随主项一起复测。`method.axis_names` 写明标尺两端的含义，`method.witness`、`witness_name` 是不参与变换的第三点和名称。第三点须远离标尺直线。所有普通副项各在自己的 `focus` 项内填 `landmarks`，主项在 `method` 填，规定长弧在 `arc` 填。若多个子项同图同视角，可以共用方法中的标尺、标尺名、第三点和误差。不同来源或不同相机时必须在普通副项的 `registration` 或独立弧的 `arc` 另填这几项，同一张三视图的不同面也要分开。每一站都按真实位置命名。`plate` 为示例图文件名去掉扩展名。

```json
{
  "method": {
    "plate": "copper-eye",
    "focus": "eye.upperlash",
    "application": "把外尾抬升和鼻侧减薄分开控制，保护眼裂内缘",
    "axis": [[72,110],[226,110]],
    "axis_names":["左内眦","右内眦"],
    "witness":[150,147],
    "witness_name":"鼻底中点",
    "landmarks": ["外尾","外尾根","外侧根","外侧坡","弧顶","内侧坡","内侧过渡","内根","内端"],
    "uncertainty_px": 1.5
  },
  "focus": {
    "eye.upperlash": {
      "source": "inputs/ref-0.png",
      "kind": "curve",
      "path": [[60,99],[71,96],[82,93],[96,90],[110,89],[125,91],[139,94],[148,99],[155,107]],
      "feature": "外端分两束，弧顶偏外",
      "control": "将外尾束的两个末端控制柄分开，并保持内眦锚点"
    }
  }
}
```

<a id="arcs"></a>
### 先定长弧，再核对同一段

先读 [长线如何决定体块](SKILL.md#先画决定体块的长线)。`plan` 展开 `head.cheek` 的正面左右，`body.bust` 的正面左右和侧视前缘，`body.waist` 的正面左右及侧视前后缘。`left/right` 按画面，`view` 另写角色朝向。沿同一层自上而下画，胸侧和腰侧在下肋附近交接。先画整条线，再命名需要复找的位置。下面是虚构的单段格式示意。

```json
{
  "head.cheek.left": {
    "source":"inputs/ref-0.png",
    "path":[[31,35],[31,40],[31,44],[32,48],[33,51],[35,54],[38,57],[42,59],[46,61],[50,62],[55,63]],
    "feature":"上段近直，转入短斜面，再渐平收到底",
    "control":"固定眶缘和颏底，移动斜面两端手柄，向上下过渡",
    "edge":{"kind":"plain","entry":"free","exit":"free","probes":[[1,[33,35],[31,35],[29,35]],[6,[37,54],[35,54],[33,54]]]},
    "arc":{
      "basis":"observed","layer":"skin","turn":[5,7],
      "volume":"口侧向前托住远颊。换斜面若颏侧凹陷，复位后改前后支撑",
      "axis":[[43,25],[67,25]],"axis_names":["左内眦","右内眦"],"witness":[55,43],"witness_name":"鼻底","uncertainty_px":1,
      "landmarks":["眶下","眶颊","颊宽处","颊下","转入","颌弧","转出","颌前","颏侧","颏底外","颏底"]
    }
  }
}
```

- `turn` 用从 1 起的点号标一段，两侧各留邻点。确为尖角可同号。图板金色带由作者指定。入、出、末为相邻弦的方向，竖直向下为零，偏向画右为正。调换图层、核对墨宽，勿把一两个像素的方向波动当美术结论。所有弧都在 `arc` 里填标尺、误差与站名，包括主项，弧会忽略 `method` 中的三项同名字段。
- 一段只追一层，`skin` 为肤缘，`cloth` 为衣缘，`ink` 为笔触。换层或发遮就停，续段另加同前缀子项，如 `head.cheek.left.tip`。看不见转向时设 `turn: []`，在该项写 `occlusion`，只画剩下的连续部分，最短两点。全遮或缺视图时，登记自绘方案或获准的生成稿，写 `basis: designed` 和 `occlusion` 说明未知。原图可见段写 `observed`。`volume` 另写三维支撑和能推翻它的视角。腰部露肤窗只约束局部覆盖。
- `prepare` 后主项沿用 `remeasure.before/after`，其余弧在 `remeasure.arcs[子项编号].before/after`，其他可见子项在 `remeasure.features[子项编号].before/after`。各自重描 `axis`、`witness`、`path`，按名称找到实际转折前后，不抄旧坐标。逐段填同一 `layer`。另用侧图时填 `image`，留空沿用主项图。若新图遮住原站，换可比镜头，仍不可比就保留未决。运行 `map face --compare` 或 `map body --compare`，先看同层三列与各段走向，再按 `answers` 逐项回答，并用反证角、实物横截复核体积。复测的是作者在图上重标的弧，未从模型自动辨认。
- **迁移。** 原记录和收据留存，在新工件重新 `plan`。经原图复核的同名测点可移入。协议 5 新增分区知识归属、跨尺度站、正脸网格、原生眼位、四条睑缘、颊颌内缘、分层发束和描线。协议 6 给三个尺度各补一个能看清关系的邻点 `near`，分列原图、设计和生成假设。新增眼口、侧视前缘、发冠与额发读数，原生额发截面、独立首看、鼻口转面和显示比较。按新模板重交测绘和复测，旧签字仅对旧版有效。

### 会话图的精度与范围

主项和每段独立长弧都要按真实取样分辨率标出不确定度。标尺长度至少是误差的四倍。对可见连续曲线，弧长达到误差的 4、16、32 倍时，至少分别实测 5、7、9 个不同位置。任一相邻段不得跨过全弧的 36%。这是程序能检查的最低取样密度。极值、拐点、遮挡、厚度收放、轮廓承接处按需要加站。不可用插值、重复点、夸大误差或虚构断口凑数。图中看不清时用获准的其他视角或单独标记的设计依据。

委托明确为三视图时，`whole` 的 `turnaround` 需要 `front`、`side`、`back` 三项。即使共用一张原图也要分开量。其他委托实际有三面时也应主动填入。各面 `source` 指向登记图，`axis` 是从上到下的两个定位点，`levels` 用同名同序的至少六个高度给出各自的 `[y,左界,右界]`。取样要到上、下四分之一内，区分可见衣缘、轮廓和人体。示例只展示一面。

```json
{"source":"inputs/ref-0.png","axis":[[216,34],[212,951]],
 "levels":{"头顶":[39,200,230],"眼线":[114,182,249],"肩峰":[195,136,292],
           "腰线":[301,158,269],"下摆":[820,37,386],"支承":[950,164,268]}}
```

### 直接影响构造的细节

- `eyes` 按[外眦回笔](FACIAL.md)在画面两侧分别记上挑端、眼白外端和下方收笔。区分连续带、单笔、缺口和自然外眦。`face` 另描上口缘、下唇、可见齿白和鼻口笔触。单行齿白只量横宽。
- `body.bust.front` 指[纯侧面胸前缘](PROFILES.md)，按同高站和上下接点两套读数判断体态与局部曲率。别用服装外缘反推素体。
- `hair` 在[发束清点](HAIR.md)里标出额发。沿[发冠内外分界](PROFILES.md)和两道束宽逐项追到梢尖。先 `map hair` 查看未归属的连续暗带，补主分界和剩余区间的 `bands.readings`，再提交。不要把正面和侧面围出的空间填实。
- 用户要求动捕或行走才按[动作选源和换撑](MOTION.md)增加对应专项。看实际委托，不随学习视频的展示清单扩大需求。

### 其他专项

- **整角 whole**　将 `width_source`、`alignment`、`tolerance_percent` 设为登记图、对齐依据和事先确定的百分比容限。`widths.height` 用可复找的高度，`shoulder`、`waist`、`lower` 为肩袖、腰身、髋或下段三带，每带按 y 递增给 `[y,左界,右界]`。至少三条不同高度，建议连续取样，存可见层中位宽。先分开袖与腰，不能把臂展当躯干。限头部等局部委托且已按原文排除身体时，可以用 `levels` 给三个字段另命名，并在 `level_constraint` 引用原话。禁止编造不可见的全身数据。
- **手部 hands**　按角色本人 L、R 记录 `orientation`，分清可见面、桡侧、掌向与手势。读[手部锚点说明](dev/hand-anchors.md)。衣袖遮挡的手臂须从前臂连续追到腕口。拇根、四指弯向与指甲要彼此支持。
- **特殊件**　把每个影响识别的孔洞、分支、扣眼、缝边、挂点等写为额外 `focus` 项。画出层序与背面固定方式。逐项说明哪些为设计假设。

```sh
python -X utf8 cw.py map whole --work work/one
python -X utf8 cw.py submit-survey whole --by 形体席 --work work/one
python -X utf8 cw.py next whole --work work/one --json
# 若有 omissions，按 COVERAGE.md 打开回查图并独立判读。可辨项退回补测。
python -X utf8 cw.py review-survey whole --by 独立复核 --verdict adopt --finding "复读原图后的取舍和保护区" --work work/one
python -X utf8 cw.py next --work work/one
```

对所有专项做完以上步骤。有缺口用 `--verdict reject` 退回。运行以下第一条后停下来，逐张看图，把它返回的全部 `required_images` 在用户会话中直接展示，按用户能看清的原尺寸分批附图，说明读到的形态和限制。展示动作和登记命令分开。发完后用真实批号、实发张数和消息标识或消息首句登记。不要写下面的占位值。没有发图能力就说明阻塞，禁止填写虚假回执。若执行者通过上游代理转发，须由上游真实展示并回传对应信息。无需用户回话。

```sh
python -X utf8 cw.py show-maps --phase survey --work work/one --json
```

```sh
python -X utf8 cw.py record-show --phase survey --packet "本批编号" --shown 6 --by 主控 --message "这次发图消息的实际首句" --work work/one
python -X utf8 cw.py prepare --work work/one
```

`map` 在 `evidence/maps/` 生成离线 HTML，原图、样点、三带和图层可独立查看。点击局部重定中心，滑块同步放大。使用本地受信任的查看器，默认不主动打开外部浏览器。没有 HTML 预览时，亲看原图和带标线的独立图、逐站检查数值，说明哪些交互未复看。图板内含私人图像，禁止上传。

`prepare` 前主控亲看实际图板，先从整角缩到局部，再回到使用尺寸。修改输入、测绘或控制后重交受影响项。`prepare` 固定本题来源、分工、方案和每项测绘摘要，生成 `review.json`。冻结后若发现原依据错误，保留本版，另起修订目录。普通模型返工可在同一题内另存版本并更新交付文件。

## 3　实际形体、同点复测和交付

有额发且制作脸部时，按[真实截面](PROFILES.md)填写 `forms.json` 中的 `face.fringe`，与头部主体选区分开。复核人先看截面页，在 `review-form face` 增加 `--fringe "占厚、束间间隙、离额与侧面遮挡的判断"`。分片而无法求厚时写出限制。

有眼睛时，`forms.json` 的 `face.eye_pairs` 需要[三对实际求值顶点](EYES.md)。在中性帧打开，另存头倾和表情。先用 `inspect-form` 检查再定稿。

`prepare` 才开启 `staging/`。在这里保存本次未压缩的 `character.blend`。先用实际素体去发、去耳、去颈、去衣物遮挡检查。填写工作目录中的 `forms.json`，仅保留本题范围内的 `face` 或 `body`。选取真实头面、躯干主体和各自解剖坐标对象，局部 +Z 向上、−Y 向前，`eye_z` 用指定坐标内的眼线高度。身体联体时用顶点组或材质选区隔离四肢，空选区会退回。示例名称须换成实际对象。

```json
{"face":{"object":"SkinHead","frame":"HeadAxes","eye_z":0.05},
 "body":{"object":"Body","frame":"Rig","vertex_group":["hips","spine","chest"],"opposite":true}}
```

```sh
python -X utf8 cw.py inspect-form --blender "/path/to/blender" --work work/one
python -X utf8 cw.py next --work work/one
```

工具以关闭自动执行的后台 Blender 重开本版工程，用视窗求值网格，输出 768 方图、正面、约 22°、45°、纯侧与 95 层横截。可选 `opposite` 增开三张反角。报告区分投影方向变化、最外支撑的深度跳变和切口。诊断用于定位，不能把开边当成皮肉折角。把反光、法线和外形分开，在最窄视角反证。程序点出的截面必须亲自查。`next` 返回 `inspection.findings` 文件，每个 H 编号保留 `measured` 原值，填实际对应的 `focus`、另一灰模方向 `counter_view`（front、near、turn、side 之一）、具体 `cause` 和 `decision`。与参考走向一致用 `reference`，有明确设计依据用 `design`，确认是切口或遮挡用 `boundary` 或 `occlusion`。未解释的真实缺陷必须返工。在 `--finding` 给出对应位置和保留或返工依据。按 `next` 逐区完成，以下仅示语法。

```sh
python -X utf8 cw.py review-form face --by 独立复核 --verdict adopt --front "正面颊颏走向" --near "眼下到耳前" --turn "近远两侧承接" --side "侧颏到颌底" --finding "横切读数和转向处置" --work work/one
```

若 `forms.json` 对某项启用了 `opposite`，该项的 `next` 还会列出三张相反方向的原生灰模。为此项加上 `--near-opposite`、`--turn-opposite`、`--side-opposite`，分别描述换边时显露的形体与原判断是否一致。此时 `counter_view` 也可选 `near-opposite`、`turn-opposite` 或 `side-opposite`。`show-maps --phase compare` 会为它增加一页反向灰模，连同其他图版逐张展示。

有问题用 `--verdict reject`，返工后重新提取并复核。工程、选择或姿态被改，旧有复核和交付资格同步失效。

按冻结的构造动作做可逆修改。保存未压缩的 `staging/character.blend`，导出同一角色的自包含 `staging/character.glb`，保留实际蒙皮与表情目标。`inspect-model` 只读当前场景中普通浮点坐标的图元，暂不支持压缩或稀疏的 POSITION。原生脚本、素材和交付模型留在本题目录。

```sh
python -X utf8 cw.py inspect-model --work work/one
python -X utf8 cw.py next --work work/one
```

### 出整角后，复核人先看无标线图

第一条生成 `evidence/model.json` 和 `first_look.workfile`。按[独立首看](FIRST_LOOK.md)给每个专项核对原图框，填写实物和反证图框。脸部有描线时另给四个角度和鼻口留白。先执行下面第一条并打开全部 `open_images`，按原貌逐项写漏项、多出、形态和换角判断。再执行下一条。发现要改的地方用 `reject`，按 `next` 回到指定工序。

```sh
python -X utf8 cw.py review-look --by 独立复核 --work work/one
python -X utf8 cw.py review-look --by 独立复核 --verdict adopt --finding "具体的整角观察和取舍" --work work/one
python -X utf8 cw.py next --work work/one
```

### 带标尺逐项复测

专项依次开放形体（face、body）、构件（如 hands、eyes、hair、outfit 和特有部件）、外观与表演（skin、expression、motion）、整角（whole）。同一阶段可并行。以 `next` 的指示为准。手部轮到时用 `python -X utf8 cw.py measure hands --work work/one`，整角轮到时再用 `python -X utf8 cw.py measure whole --work work/one`。进入下一阶段前，对本阶段各项执行 `map 专项 --compare`，逐一看图并 `review-part`、处理反馈。每个 `review.json → items → 专项` 应包含以下内容。

- `before`、`after`、`other_view` 分别指向改前、改后和反证视角的独立图像。`remeasure.before` 和 `remeasure.after` 分别填写各图原坐标的 `axis`、`witness` 与 `path`，锚点方向和复测点次序必须与最初一致。工具只平移、转动、等比缩放，不能消除透视、表情和姿态差异。比较页给出叠线、逐点偏差、距离变化及偏离更远的点。转面或遮挡导致点不对应时先改用可比镜头。
- 每项 `revisit` 回答 `region / joint / detail / use` 四个实际观察。原始整角对照用 `body.ratio` 的原图裁框。先更新 `revisit` 再执行正式复测，记录改变会更新图板。
- T、L、F 分别标出颊颌短折、睑缘分段与发束走向的疑点。M 检查外眦与口缘、露齿，P 检查侧视胸前缘，B 检查额梢与留白，C 检查发冠宽度及多出的线。另看描线 `blockers`、正脸 `levels` 和分束 `locks`。各方面都到对应反证视角核对。
- `map 专项 --compare` 会按子项返回 `reading`。`findings` 用 D 编号列出距离增加超过读图误差的站位，用 G 编号汇集各子项中其余改后距离仍超过两倍读图误差的站位。两类都要核对全部点，填写 `cause`、`decision` 及 `counter_view`。后者必须是该专项的 `other_view` 相对路径。结论须有反证图支持，视角、遮挡和保护项取舍分别用 `projection`、`occlusion`、`tradeoff`。真实缺陷先返工。没列出文件时无需补造异常。
- `answers` 逐项沿用原来的 `control`，填写实测 `result` 和改后局部 `proof`。`response` 写变化，`protection` 写保护区复测，`challenge_result` 写反证视角，`rollback_result` 回答退回条件，`limit` 写限制。`decision` 可为 `adopt`、`revert`、`unresolved`。后两种须继续处理，不能报完整候选。若退回后决定用原版，按最终采用的实物重新比较。
- 整角另填 `width_render`、`after_widths`，保持同尺度同层。上下反向的变化写 `width_explanation`。超出事前容限必须返工，不得改阈值或只写解释。整角的成片和反证图用 PNG。手部提交两手的锚点及掌、背、轻屈，见[字段表](dev/hand-anchors.md)。
- 把原生冷开、交换件重读、整角使用尺寸与局部复核、换装与未决项写进 `evidence/inspection.md`。需要表情时在 `evidence/expressions.md` 写控制映射、半程、互斥、组合、实测和复位。专业复核者先打开图板，再签署可追溯的观察结果。

有用户反馈时立即记录，不必等到交付。`flag` 使该专项的旧复核失效。用本版同子项证据复核后，`resolve` 引用 `answers` 中的同一个 `proof`。没有问题无需运行这两条。

```sh
python -X utf8 cw.py flag hands --focus body.palm --by 主控 --finding "用户指出左手掌面与拇指顺序矛盾" --work work/one
python -X utf8 cw.py map hands --compare --work work/one
python -X utf8 cw.py review-part hands --by 独立复核 --finding "本题实际观察、反证和限制" --work work/one
python -X utf8 cw.py resolve hands --issue 问题编号 --by 独立复核 --proof evidence/palm.png --finding "该手的改后证据与原问题如何对应" --work work/one
```

每个专项都要 `review-part`。若未看过本版比较页，命令会先生成页面并停在待复核。查清问题后继续。改模型要从 `inspect-form` 重开。所有专项通过后生成复测图，再次直接展示所有 `required_images`，包含同标尺三列图和原生形体图。将 `record-show` 中示例值换成实发信息。

```sh
python -X utf8 cw.py show-maps --phase compare --work work/one --json
```

```sh
python -X utf8 cw.py record-show --phase compare --packet "本批编号" --shown 7 --by 主控 --message "复测消息的实际首句" --work work/one
python -X utf8 cw.py check --work work/one
python -X utf8 cw.py finish --by 主控 --finding "本版真实适用边界和未验证项" --work work/one
python -X utf8 cw.py deliver --json --work work/one
```

**必须把程序完成章原图展示给用户，并附同编号 ZIP。** `finish` 仅记录主控结论。`status` 和 `verify-seal` 不出件。`deliver` 每次从当前工件重算全部依赖，核对工程、复核、反馈、图版、记录和打包字节。程序在 `release/编号/` 一次性放入两件成品。ZIP 含章、清单、原生与交换件、整角和反证图、检查说明。不要将私有路径、凭据或非授权信息写进交付说明和原生工程。

宿主应从可信版本现场执行最后一条，拒绝异常、空输出及非零退出码。只有 `can_deliver=true` 时按返回的 `attachments` 原序展示章、附包并核对 `sha256`。禁止手写、复用旧章、提交在制目录或事后追认。出现新反馈立即 `flag`，旧包只保留为历史。遇到损坏先隔离旧目录再检查。离线 `python -X utf8 cw.py verify-package --bundle 文件名.zip` 只检查包内一致性。原工作目录 `verify-seal --work work/one --json` 可核验此刻是否仍有效。

状态码 3 表示有待办，2 表示输入或文件阻塞。按 `action` 或 `reason` 返工。流程章确认本版资料齐备，无法证明外部发送、执行者身份、刻意伪造、造型审美或用户认可。发图登记是主控的具名记录，宿主如果有消息接口还应核对实发附件。用户要求停时立即停。

<a id="demo"></a>

### 4　可选演示

有表演需求且用户未拒绝时，先运行 `python cw.py notice --work work/one`，**将提示发到用户可见的对话**。说明将启动本地预览、可以随时说停。终端输出本身不能算已告知。无需等一次“同意”。用户已拒绝就直接执行 stop。

```sh
python cw.py demo --work work/one --notified
```

可用 `--godot` 指定已安装的 Godot 4 可执行文件，或设置 GODOT。只对已审阅的本地资源运行。预览取第一个骨架，识别 chest、head、spine、upper_arm.L/R，次级骨用 Hair、skirt.、pendant. 前缀。适配其他绑定先核对骨名、局部轴与蒙皮。拖动旋转、滚轮缩放，Space 暂停主动作，A/D 调姿，L 转灯，P 开关弹簧，R 复位，Esc 退出。弹簧近似随动不含布料碰撞。未匹配时不得声称实时效果可用。

**用户一说停，立刻执行** `python cw.py stop --work work/one`。仅本题预览读取该停止标记并退出，标记保留，拒绝后续自动启动。不要关闭其他项目或改用浏览器继续演示。未拒绝但没有引擎时可提供离线工作台，明确区分已有动画回放和实时模拟。
