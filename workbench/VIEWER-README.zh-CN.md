# 角色工作台实物3D视口（03）
 
## 离线入口、版本与许可
普通 HTML（包括本地 file://）按下列次序使用，无运行时外网/CDN/ESM import map：
 
    <div id="view" style="width:100%;height:480px"></div>
    <script src="viewer.js"></script>
    <script>
      const v = WorkbenchViewer.create(document.querySelector('#view'), {
        onChange(info) { /* 更新技术/属性面板、真实 clip / morph 列表 */ }
      });
    </script>
 
viewer.js 为真正 bundle：官方 Three.js r180 / npm three@0.180.0，官方 OrbitControls、GLTFLoader、OBJLoader、MTLLoader，esbuild@0.25.10 构建成传统 IIFE；完整源入口 viewer-source.js。官方 npm 包实际SHA256 ad66d724565ee29a2467277fa84daa5ed0211d6b8d446e9ef29f6bae0cd14144；完整版MIT版权与许可见 VIEWER-THREE-LICENSE.txt。Three.js项目 https://github.com/mrdoob/three.js/tree/r180 ，官方npm https://www.npmjs.com/package/three/v/0.180.0 。临时构建目录、npm缓存、测试浏览器均非工作台运行依赖。
 
高级源修改可在临时开发目录安装固定 three@0.180.0 和 esbuild@0.25.10，将 viewer-source.js 复制到与node_modules同级，执行：
 
    npx esbuild viewer-source.js --bundle --format=iife --target=chrome100,firefox100,safari15 --minify --legal-comments=inline --outfile=viewer.js
 
保完整 MIT 文件与 bundle 许可注释。用户无需安装任何库或联网使用已构建的 viewer.js。
 
## 真支持范围
- 3D WebGL2真实几何、材质（Three glTF物理材质/受支持扩展；非原生产软件光照/NPR完全等价），顶点/三角、真实层级、实际skinned mesh、真实骨骼及实际AnimationMixer clip。
- GLB 与 glTF 2.0，内嵌或作为多文件**同时选择**本地 .bin/纹理。加载器仅接受 local File、由浏览器创建的blob、data URI；拒绝用户文件给出的绝对/外网 URI，因此不会绕出去下载资源。对同名文件无法唯一对应会要求真实资源选择；不猜远端文件。压缩 Draco/Meshopt/KTX2/BasisU 未带解码器，要求未压缩版本。VRM专用扩展、Blender原生、FBX等不保证；不能加载则明确报错。 
- OBJ 基础网格/法线/分组，可同选本地 .mtl 及纹理；OBJ没有真实动画/骨骼/形态键，明确 not available。
- material 为已加载的原 Three 材质。solid/wireframe/normals 是实际顶点的结构预览，灰模可能使源Alpha载片显为不透明；不能当原绘制眼睫/头发色层。界面默认多级灰、骨点小面积蓝。轨道旋转/平移/滚轮缩放，fit实际包围范围，正/背/左右/顶底/45°；原 glTF +Y 向上，默认 front 是相机 +Z 方向，OBJ不替原作者猜轴。
- 有真实skinned mesh骨骼才显示真实骨点/真实父子连线，非根据形状推测骨架。真实clip绑定原动画通道，时间单位秒；手动Morph改变实际morphTargetInfluences，无虚构表情。不改源文件，也不提供GLB导出/新UV/重拓扑/AI自动建模。实际动作/形状的专业性与交穿需完整角色另验。
- 缺WebGL或上下文丢失会显示 not available。多视独立create，每个视口拥有独立资源、需 lazy 初始化并用dispose释放；不要让四独立GPU视口同时自己play，宜由一个主视口同步seek；独立模型在每视口分别编辑，非共享实时几何。
 
## API（稳定）
- WorkbenchViewer.create(container, opts) 返回 API。container需可见且高度不为0。opts.onChange(info) 在加载/控制时更新，播放时约160ms节流。
- await loadFile(fileOrFiles, resources?)：File / FileList / Array。若glTF外部文件，用户应一并多选主文件和所有配套文件。await loadBuffer(buffer,name,resources?)：ArrayBuffer/TypedArray或文本，resources为File数组。成功返回实际getInfo；失败reject，并在info.error记录。若已有资产，失败新加载不自动用假资产替代。
- fit(), setView('front'|'back'|'left'|'right'|'side'|'top'|'bottom'|'45'|'front45'|'front-left'|'front-right'|'iso'), setMode('material'|'solid'|'wireframe'|'normals'), setGridVisible(bool), setAxesVisible(bool), setSkeletonVisible(bool).
- getInfo(): available,loaded,loading,fileName,format,meshCount,vertexCount,triangleCount,boneCount,skinnedMeshCount,materialCount,morphTargetCount,nodeCount,lineCount,pointCount,clips,morphs,nodes,sceneTree,activeClip,activeClipLabel,duration,time,playing,speed,skeletonVisible,gridVisible,axesVisible,mode,view,error,warnings,threeVersion,coordinateConvention,bounds。
- getClips(): [{name(唯一可传API),label(原clip名),duration(秒),trackCount,index}]。selectClip(name/index/clip对象)只选并停在起始或已有时间；play(name/index/对象或当前)真实播放一次，末端停住；pause(), seek(seconds), setSpeed(0.05..5), getCurrentTime()。没有真实clip时返回false。
- getMorphs(): [{name(唯一可传API),label,targetName,meshName,index,value,min,max,overridden}]。glTF 2.0按官方Loader真实 node/mesh/targetIndex 同一逻辑weight聚合一节点内重复材质primitive，不跨实际不同node合并；附 sourceNodeIndex,sourceMeshIndex,memberCount,effectiveMemberCount,hasPositionDelta,hasGeometryDelta,positionDeltaMax,normalDeltaMax,tangentDeltaMax,mixed,memberValues。effectiveMemberCount只数实际非零POSITION delta成员；正常导出极小NORMAL数值或法线专用形态单列，不冒称物理位移。不同节点同名目标仍用唯一键区分。setMorph(name,value) 实际改指定形态权重；已手动设置的权重在真实动画更新后作为明确手动override保留，clearMorph(name?)可解除并恢复当前源clip。默认滑块0..1，当前值超出则显示真实区间；不宣任意超范围形变安全。
- getNodes(): [{id,name,type,parentId,mesh,bone}]；getInfo.sceneTree有children。getNodeTransform(id或唯一name)返回真实源节点当前position/quaternion/scale/worldPosition/worldQuaternion/worldMatrix，只读。
- dispose() 清理摄像控制、动画、GPU资源、局部资源Blob URL及canvas。
 
接口演示仅匿名合成素材。本地测试日志及任何无法验证的能力见 VIEWER-TEST-RECEIPT.txt。
