# 来源与范围

Formdraft 原创流程、代码、文档、示例设计及工作台自有部分以 [MIT](LICENSE) 提供。原生示例由程序生成。测绘图册限于原创铜发学者的独立试作与原创结构示意，图解、标注和图表随仓库以同一许可提供。使用者输入的参考图、外部工程、工具本身和第三方素材各自遵循原许可。

工作台的 viewer.js 与单文件 HTML 内含 Three.js r180 及其官方控制器、加载器。版权归 three.js authors，完整 [MIT 声明](workbench/VIEWER-THREE-LICENSE.txt) 随附。可读入口为 [viewer-source.js](workbench/viewer-source.js)，构建说明见 [查看器](workbench/VIEWER-README.zh-CN.md)。在 workbench 目录运行 `python build-single.py` 可将本地资源嵌入 HTML。内置示例来自 [匿名演示构造器](workbench/build-demo-glb.py)，与 examples 中的角色分开。

Blender、Godot、Python 及其外部依赖不随本仓库分发。
