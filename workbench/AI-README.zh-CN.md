# 角色工作台 / AI 可直接编辑的数据契约

本地 HTML 工作台的数据层只有普通 JavaScript 与 JSON。**不是模型生成器、服务器、模型存储服务或原文件编辑器**。可以让自己的 AI 在本地读写 JSON、修改 HTML/JS，重新导入查看结果；无需账户、远程上传或后台接口。真实模型及动画由查看器实际解析，数据层不凭文件名“造”动画、评分、测绘值或角色身份。

## 1. 最小项目（AI 可直接生成 JSON）

```json
{
  "format": "workbench/v1",
  "title": "我的角色项目",
  "character": {"name":"", "intent":"独立作者设计", "style":"", "description":""},
  "assets": [
    {
      "id":"a-model",
      "name":"character.glb",
      "type":"glb",
      "mime":"model/gltf-binary",
      "versionId":"v1",
      "missing":true,
      "missingReason":"等待用户选择实际模型",
      "externalFile":{"name":"character.glb","mime":"model/gltf-binary"}
    }
  ],
  "versions":[
    {
      "id":"v1", "label":"首造", "createdAt":"2026-01-01T00:00:00Z",
      "status":"draft", "summary":"仅为作者意图，不宣模型完成。",
      "assets":["a-model"], "metrics":[], "feedback":[]
    }
  ],
  "currentVersionId":"v1",
  "views":{"viewer":{},"compare":{}},
  "measurements":[]
}
```

示例时间只是合成说明，实际项目请填写真实日期或保空；不自动赋予旧记录日期。ID 稳定，不能把版本/资产名称当ID。资产ID在项目中唯一，版本通过ID（不是复制文件字节）引用它。版本新增请另填id，保留前版与 previousVersionId；不要覆盖原版或把“完成机械局部”变成“ART通过”。status是作者记录，未限定枚举；draft/in_progress/pending_review/accepted/rejected/HOLD/unknown均可，用户决定accepted。导入时悬空引用、重复ID、版本祖先循环、非JSON或不支持格式都会清楚拒绝。没有当前版引用时，不自动猜“最后一个”就是当前版。完整契约见 PROJECT-SCHEMA.json；schema便于AI生成，runtime会额外检查跨字段引用、安全URL和大小。补字段时保持未知字段原意，勿把没有证据的输入补成真观测。

## 2. 实际资源与安全的本地JSON流

- **GLB/GLTF/OBJ**：用户选择实际本地文件，经File API给本会话对象URL；GLB额外核真实12字节magic/version/length。GLTF/OBJ的材质、外部贴图需要实际本地伴随文件及查看器明确授权处理；数据层不解析模型、不自动请求外站。GLB头合规不等可渲染、有效骨权或有动画。
- **PNG/JPEG/WebP/GIF/AVIF** 和 **普通文本/CSV/TSV/JSON/Markdown/LOG** 可作为小图、测绘文件、日志、本地参考。未知文件类型只保记录/文件引用，不执行。SVG及HTML/JS URL从不作为可执行内嵌源；用户文本应以 textContent 或纯文本框显示。
- 小图/文本单文件上限256 KiB，可选内嵌；一次导入与一次单JSON导出总预算2 MiB。模型和大文件默认独立保留，即使小GLB也不会硬塞进JSON。导出会把会话blob URL移除并标 missing、externalFile（文件名、MIME、大小、若有则相对路径）。**原始文件仍在自己的磁盘**，请自行与项目JSON一同保存；工作台没有写用户原文件/目录的权限。恢复界面可用真实File重新关联原ID。
- src允许本会话由数据层创建的可信blob URL、白名单小图/文本base64 data URL、无越界的本地相对路径。没有http/https、file绝对URL、javascript、data:text/html、data:image/svg+xml、路径穿越；来源中途插入恶意URL时拒绝整个manifest而非自动访问。相对路径在导入本地JSON时未经浏览器验证，保留路径并标missing:true；AI知道本地包路径时可显式验证后重新关联（不是证据缺失时直接改成false）。
- 文件选择不会授权所有兄弟目录。超大资产单独保存及引用，不能假称JSON恢复已打开外部文件。过期blob在导入/恢复会安全标missing而非重用旧会话地址。
- 未知JSON字段可自由附加，例如 measurement 方法、坐标、单位、原source owner、observed/inferred/unknown、各工具receipt、AI提示、小部件材料/拓扑归属；普通扩展字段原样保留。拒绝 __proto__/prototype/constructor 等危险键（安全例外），不接受内存File/函数或循环对象。未知字段中的URL/HTML只是数据，**渲染时禁止 innerHTML / eval / 非白名单网络地址**。扩展字段过大时拒绝导出，明确分文件，而不是隐式删作者数据。
- 所有内容读取/导出均在本机浏览器内；本模块没有fetch、XMLHttpRequest、服务器接口。只在用户主动打开查看器本地资产时读取它。

## 3. JS API（全局 window.WorkbenchProject）

```js
const W = window.WorkbenchProject;
const p = W.createDefault(); // 新草稿，无假模型/指标
const normalized = W.normalize(p); // 复制且验证；错误为 ProjectError，包含 code
const loaded = await W.loadProject(fileInput.files[0]); // File、Blob或JSON字符串，不接受URL请求
const imported = await W.ingestFiles(assetInput.files); // asset[]；只返回，不自动改项目
p.assets.push(...imported); // AI或用户明确选择归属后再添加到某个版本
p.versions[0].assets.push(...imported.map(a=>a.id));
const actualLocalFile = W.getFile(imported[0].id); // 本会话File或null，供真实查看器读取
const safe = W.safeAssetSrc(imported[0].src); // 仅返回安全本地源或null
const fixed = await W.relinkAsset(p.assets[0], replacementFile); // 保原ID及普通元数据
p.assets[0] = fixed;
const txt = await W.readLocalText(p.assets.find(a=>a.type==="log")); // 纯文本，不执行
const exported = W.saveProject(p, "my-character.json", {embedSmall:true});
if (!exported.ok) console.error(exported.error);
else console.log(exported.warnings);  // 大文件未打包、需另存的清单
const preview = W.saveProject(p, "project.json", {download:false,embedSmall:false});
// preview.json/preview.project 仅离线给AI或其他代码；不触发下载
const saved = W.saveLocal(p); // 仅 metadata，见下
const restored = W.loadLocal(); // {ok,project,warnings,error?,empty?}; 空返回project:null
```

saveProject返回 {ok,project,filename,warnings,bytes,json} 或 {ok:false,error,code}；由浏览器弹出下载，**不会覆盖原输入文件**。saveLocal/loadLocal默认键 workbench/v1:project，可传独立键；localStorage只存metadata/普通文字/测绘摘要、版本关系、相对文件引用等，不存模型/blob/data URL/真实文件payload；已知实际资产内容字段及任意 data/blob 内容会从metadata副本移除并明确warnings，普通扩展字段仍在。持久容量上限1 MiB，浏览器隐私模式/配额/权限失败返回ok:false，需向用户显示，可改为下载JSON。没有任何“自动云同步”。本模块只建议保存，不能把 localStorage 成功当原文件已写或完整资产备份。

## 4. 自定义 UI 字段与真实动作

views.viewer 可记录实际选择的模型ID、观察角、相机模式、实际clip name/time、实际morph name/value。views.compare 可记录两个版本、图层、叠加方式或辅助线。version.metrics/feedback/measurements 用实际来源/作者理由写入，输入不够写unknown。编辑者可增加自定义字段；数据层保留并验证为JSON，但不自动把它们解释为几何、骨骼或生理。

建议滑块契约（自主字段，仅是例子）：

```json
{
  "sliders":[
    {"id":"smile","label":"微笑","min":0,"max":1,"value":0.3,
     "binding":{"kind":"morph","assetId":"a-model","targetName":"Smile"}},
    {"id":"height-note","label":"作者高度意图","min":0,"max":1,"value":0.5,
     "binding":{"kind":"metadata","note":"仅保存意图，不驱动任何几何"}}
  ]
}
```

只有查看器从当前真实模型读到实际 Smile morph 且成功绑定时才可称驱动。实际 clip、morph、bone 名由查看器提取；未知或不存在的目标应标注未绑定，不能编造动作/骨骼。自定义滑块metadata可供AI之后做真实模型修改，但不能宣可编辑形变量已存在。

## 5. 慎用 API 输出

- 如果导入后需显示文本、文件名、日志、反馈，行内用 textContent，下载链接只用 safeAssetSrc，任何未知URL不自动请求。大文件原始伴随件需用户实际提供。
- 切换版本应根据版本真实assets引用，而不是根据时间、文件名自动弥补。asset.versionId只是声明；未列入versions.assets不等已绑定。重新关联合适的真实文件后保原asset id及版本引用；如果是不同候选，使用新ID和新版本。
- loadProject和normalize失败应保之前有效项目，显示明确信息。保存返回错误时不可反馈“已保存”。
- releaseAsset(id) 可在彻底移除资产后释放本会话对象URL；clearRuntimeFiles() 可在用户确认切换为另一个导入/恢复项目后清空所有旧会话文件映射，避免同名ID误指旧文件（不要在当前仍需使用实际File时清空）。getFile仅能读取本会话实际File。通过File API导入的任何资产均不写回原文件。

此预设是可由用户AI继续改写的离线工作台骨架，不是冻结的强制流程或模型建造结论。
