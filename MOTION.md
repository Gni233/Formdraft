# 需要动作时，先选能暴露问题的片段

先按原始委托区分静态、可绑定、可表演和交付动作。用户只要绑定就测关节活动与归零。明确要动捕或步态时，`plan` 分别给 `motion` 增加 `rig.retarget`、`rig.stride`。程序按词义提示可能的工作，交付范围以原文为准。学习材料里出现过某个动作，不代表需要制作这个动作。

## 动作来源与适用条件

| 目的 | 可查的原始资料 | 拿来验证什么 |
|---|---|---|
| 同一动作不同表演风格 | [Bandai Namco Research 数据集 1](https://github.com/BandaiNamcoResearchInc/Bandai-Namco-Research-Motiondataset/blob/master/dataset/Bandai-Namco-Research-Motiondataset-1/README.md)，175 段，30 fps，BVH 和 JSON | 先看普通步行，再用另一种风格检验步幅、重心与转向。鞠躬可以检验颈、腰、发和衣的延迟 |
| 转身、左右挥手 | [数据集 2](https://github.com/BandaiNamcoResearchInc/Bandai-Namco-Research-Motiondataset/blob/master/dataset/Bandai-Namco-Research-Motiondataset-2/README.md)，2,902 段，30 fps | 同一骨架查左右对应、肩胛和腕部局部转角。挥手还应看肘腕相位和手掌方向 |
| 换撑、起跳与落地 | [CMU Graphics Lab](https://mocap.cs.cmu.edu/)，按受试者与动作编号选片 | 配套使用该受试者标定的骨架，查落地前后的速度和脚底。手、趾可能有噪声，指和拇指通道没有真实采集，手势另做 |

两套 Bandai 数据的许可均为 CC BY-NC 4.0，MIT 在该项目中适用于其 Blender 可视化脚本。商用委托另选允许该用途的数据或先取得授权。[许可原文](https://github.com/BandaiNamcoResearchInc/Bandai-Namco-Research-Motiondataset#license)

CMU 允许研究和将数据用于商业产品，禁止把动作数据本身直接转售，转换格式后同样适用。按[库方说明](https://mocap.cs.cmu.edu/)保留来源、署名和片段编号，勿批量抓取。Formdraft 的 MIT 许可不扩展到外部数据。本仓库未打包这些片段，也不会自动下载。优先用用户已授权的现有内容。

## 从一个关节开始，再放回整角

1. 记源文件、原始帧间隔、骨架版本、单位、前上轴、左右和目标时长。保留原动作。导入后比对第一帧、一次明确接触和最后一帧的秒数，排除按新帧率直接套帧号造成的变速。
2. 先并排放静置姿态。分开总根位移与骨盆相对运动。按关节功能、父子关系和局部骨轴配对，消除 A/T 姿态差。用只屈肘的短段验证手腕没有再吃一次前臂旋转。扭转辅骨先分解再分配，未映射的装饰骨保留静置或单独驱动。
3. 以支撑脚落地为起点。标后跟初触、全脚承重、前掌滚动、离地与对侧接管。分别跟踪后跟和前掌处的鞋底实点，给世界空间画地线。逐段报告接触时长、切向漂移、法向离地或穿地量。滚动时只锁当前支点，改足底高度前查鞋跟和腿长。原地循环还要合回根运动再测。起跳看最低蓄力、离地、腾空与落地缓冲。
4. 先让人体单独通过，再加衣、发和饰件。换向查最大偏角、碰撞、回稳和中间帧穿透。用相同驱动分别看开启和关闭次级运动的结果。每条链说明固定端、自由度、碰撞对象、阻尼和复位方式。根据实际分区和变形需求选择骨数。
5. 在原生工程和重新导入的版本上各读同一动作，复核支撑和复位。分别记录骨骼姿态、皮肤、表情和物理能否保留。可编辑工程里能动，不能直接推定交换件也保留驱动。

## 实机演示

先告诉用户准备启动什么、将展示哪些动作和物理反馈，并明确可以随时叫停。按 [演示步骤](PROCESS.md#demo) 登记后再启动。用户叫停即结束本题演示。

在 Godot 中按[骨架重定向文档](https://docs.godotengine.org/en/stable/tutorials/assets_pipeline/retargeting_3d_skeletons.html)比对 Bone Rest 和 BoneMap，逐骨确认自动映射。用 [SpringBoneSimulator3D](https://docs.godotengine.org/en/stable/classes/class_springbonesimulator3d.html) 时先处理骨架缩放，另核对弹簧的碰撞对象。预览器自带的摆动、实际动捕与角色专用物理要分别标明。
