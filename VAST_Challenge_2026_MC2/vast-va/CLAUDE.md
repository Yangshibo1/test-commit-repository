# VAST VA 独立开发边界

这是用于完成 VAST 任务的独立可视分析（VA）系统，不是 AgentVAST 插件或页面。

- 仅在此文件夹内开发；不得修改上级 AgentVAST 的 frontend、agentvast、依赖清单、导航、API 或启动流程。
- 自己维护前后端入口、依赖、测试、数据源配置及运行产物；不导入 agentvast Python 模块，不挂接其工作台。
- 原始 VAST 数据只读；source.json 指向本地数据，不将数据、机器路径或答案材料提交。
- 正式测试放 tests/，临时验证放 scratch/，运行产物放 result/。
- 当前首版：单发帖锚点 → UTC 时间窗口 → 事件时间线 → 联动事件表及原始证据。不自动推断因果。
