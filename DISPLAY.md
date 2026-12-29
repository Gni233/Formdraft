# 同一角色换到交换件后，哪些颜色还在

先问眼、发、皮肤、服装和配件各靠什么得到颜色。分开底色、顶点色、贴图、自发光、粗糙度、阴影、背景和显示变换。在制作一批相同材质前，先拿一深一浅两个小面做本机导出、空场景重开与同灯实拍。保留可以独立调节的原生材质。重开丢掉的效果要找到对应的载体。

## 首造前决定如何保存材质

- 深色发束在重开后发灰，先看出现问题的材质是否共用顶点色。glTF 把 `COLOR_0` 乘到底色，自发光另外读取纹理和系数。没有发光纹理时，系数会直接决定发光颜色。原生节点把顶点颜色同时连到底色和自发光时，应验证两路都随顶点变化。参见 [glTF 材质](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html#materials)和[自发光纹理及系数](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html#material-emissivetexture)。
- 需要光照时，保留底色层次。若设计确有局部发光，给变化的发光颜色独立贴图，核对 UV、颜色编码、采样和强度。材质本来没有自发光时，两边都检查是否意外加了常量。固定颜色发光本身可以成立。`inspect-model` 的 `check_vertex_emission` 只提醒核实材质意图。
- 若整幅一同偏亮，先复核相机、姿势、实际布光、曝光、显示变换和背景。若只在细边跳动，放大检查像素覆盖、描线层、深度重叠和透明排序。不要为迁就导出而改原稿颜色。原画还原、原生外观与交换件一致性分别判断。

## 提交同机位证据

先用试样检查导出路径。同一张图可重复指定多个实际站位。读取试样不会代替正式交付核对。

```sh
python -X utf8 cw.py sample-display evidence/prototype.png --reopened evidence/prototype-glb.png --at 36 44 --at 80 92 --work work/one --json
```

`prepare` 在 `review.json` 的 `items.whole.display` 列出本题材质区。填实际用过的观察条件和新文件。`whole.after` 是整角原生 PNG，`display.export` 是把 `staging/character.glb` 读入空场景后的独立 PNG。有描线时复用 `linework.export` 这张图。两者分辨率、实际裁幅、相机、姿态、背景与颜色管理一致，不裁图补位。换了 GLB 就要重新打开、渲染并更新摘要。

`sites` 为各区选有代表性的可见位置，坐标来自最终 PNG，左上为原点。选暗发时避开轮廓、空隙和高光，眼睛分开看瞳、虹膜和白点，暗衣与浅饰分别取点。每个位置写明实际部位和颜色层。还可以补站，名称不能重复。默认取中心及前后两像素共 5×5。小色块可用 `radius: 1`，半径范围 1 至 8。取不到稳定内区时另拍近景。背后或头发遮住的构件，移到 `other_views` 里逐项对照。

以下是假设的局部委托示例。请用本题的模板、坐标、文件与观察替换。

```json
{
  "glb_sha256": "填 inspect-model 返回的当前 digests.glb",
  "export": "evidence/reopened.png",
  "setup": "正交正面，浅灰背景，同一盏左上面光和显示设置，均在静置位",
  "assessment": "头顶暗底与脸颊接近，背后带结在转面可辨，睫尖仍有轻微采样差异",
  "sites": {
    "skin": {"feature":"左颊亮部", "at":[616,470]},
    "hair": {"feature":"发缝右侧暗面", "at":[656,178]},
    "eyes": {"feature":"近眼虹膜中央色带", "at":[647,356], "radius":1}
  },
  "other_views": [
    {"native":"evidence/rear.png", "export":"evidence/reopened-rear.png",
     "sites":{"tether":{"feature":"系带后结的折入面", "at":[382,227]}}}
  ]
}
```

执行 `python -X utf8 cw.py map whole --compare --work work/one --json`。`display` 给两张实拍的区域读数和疑点，`review-part whole` 复算。`show-maps --phase compare` 出具同图对照页。若任一处显著偏移，先检查两次成像条件与站位，再查实际材质。重开验证要在导出后立刻做，避免到总审才返工。

## 如何读数

同一坐标下逐像素求重开值减原生值，按通道取中位数。分别取两边颜色的中位数再相减有时会得到不同的值。整幅另按长边约 120 格分区，每区均匀取 5×5 个样点。这里用 8 位 RGB 码值检测明显漂移，不能据此推断物体反射率、贴图颜色或美术分数。

本工作流把任一通道偏移绝对值超过 32 的材质站列为返工项。整幅有至少 4 格且超过全部分区的 1% 发生同样幅度变化时，也需返工。该阈值是工程筛查约定，不能保证未取样的细条、局部遮挡、运动或第三方引擎的外观。低于阈值仍须肉眼审查。
