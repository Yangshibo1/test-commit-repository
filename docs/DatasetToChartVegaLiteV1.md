# Dataset → Chart Agent 能力模块：Vega-Lite 首版方案

日期：2026-11-12。状态：首版工具链与工作台已实现，位于 `feature/dataset-to-chart`；`trace-v1` 保留原快照。本文保留整体设计，实际可用范围及操作见 [图表工作台](ChartingWorkbench.md)。

当前实现已包含真实数据注册与画像、四类单视图图表、共享主题、实际编译/渲染、Agent CLI、当前 Claude 会话的绘图与修改 Prompt、人工属性编辑、版本与冲突保护。Node 预览采用 Vega 实际执行后导出 SVG，再由 sharp 生成 PNG；网页通过 Vega-Embed 渲染。尚未实现独立模型视觉审查服务、任意 transform/layer、完整多人协作及下述 20 任务能力评估。Agent 的真实任务生成质量仍需后续评估，不能由模板和工具测试替代。

## 目标与首版范围

输入一个已注册的数据集和用户分析目标，Agent 完成数据理解、选图与编码、生成、渲染检查和有限修订，输出风格一致、可交互、可复现、可继续编辑的图表。

首版由现有任务 Agent 编排，模块提供确定性工具；不额外启动一个与原 Agent 并行决策的分析 Agent。模块可独立运行，Trace 的会话、Event 和 Artifact 关联作为可选适配器。

首版支持 CSV 与记录数组 JSON 的单表输入，柱状图、折线图、散点图、热力图，以及各模板已声明的分组和交互。包含统一提示、单图属性入口、自然语言修改入口；完整多人协作与自由排版留待下一阶段。关系网络、复杂地理图、3D 图明确返回暂不支持，不将任意自定义 JavaScript 当作首版兜底。

## 技术选择

| 层 | 选择 | 职责 |
| --- | --- | --- |
| 图形源语言 | Vega-Lite 原生 JSON specification | 标记、编码、图层、参数与交互；不重新发明图形语法 |
| 编译与运行时 | Vega-Lite compiler + Vega | 从源规范编译并运行图表 |
| 页面集成 | React + TypeScript + Vega-Embed | 预览、交互和属性界面；不是完整图形编辑器的现成替代品 |
| 数据与文档 API | Python + FastAPI | 数据注册、画像、语义校验、图表版本和操作日志 |
| 编译及预览 worker | Node + Vega 实际执行 + SVG + sharp；运行时交互测试与网页人工验收 | 产生实际预览、编译诊断和交互检查结果；浏览器自动视觉评估留待扩展 |
| 持久化 | SQLite + 内容寻址的本地文件 | 当前版本、修订记录、数据快照、图表规范及导出产物 |
| Agent 入口 | 专用 CLI 包装同一组服务接口，后续可再提供 MCP | 与现有 Claude Bash 工具兼容，不依赖强约束 Run 才能使用 |

通过锁文件固定 compiler、runtime、embed 和 schema 的兼容版本，在产物 manifest 中记录具体版本。字体和主题也版本化。浏览器与预览 worker 使用同一份解析和主题合成代码；源 Vega-Lite JSON 为权威描述，编译后的 Vega、图片及运行时 signal 状态是派生产物。

## 能力处理链

```mermaid
flowchart TD
    A[数据集与用户分析目标] --> B[数据注册与程序画像]
    B --> C[Agent 检查语义与制定图表方案]
    C --> D[必要的数据准备与版本登记]
    D --> E[生成原生 Vega-Lite 规范]
    E --> F[字段/统计语义/主题策略校验]
    F --> G[统一编译与实际渲染]
    G --> H[程序检查与 Agent 视觉审查]
    H --> I{需要修订且预算允许?}
    I -->|是| E
    I -->|否| J[保存图表版本、交互视图与质量报告]
```

### 1. 数据注册与理解

- 注册原始文件、内容哈希、数据版本、行数、字段类型和来源；画像提供缺失率、基数、数值范围、分布摘要及有界样本。
- 统计来自实际程序计算。抽样或近似统计必须标明方法与覆盖范围，不以样本结果冒充全量统计。
- 物理类型和语义类型区分：数字编号不自动当连续量，日期需明确解析和时区，比例需明确分母与单位。
- 样本附带可追踪的行标识；聚合结果登记分组键和转换来源，不能按当前图上排序位置冒充原始行号。
- 数据集不会唯一决定图表。缺少分析目标时，Agent 提出有限的探索方向并说明假设；影响统计口径的歧义需要向用户澄清。

### 2. 图表方案

Agent 输出简洁、可审阅的设计决定：问题、图表类型、字段映射、聚合/过滤/排序、单位与时间粒度、需要的交互，以及选择依据。这是设计说明，不采集隐藏推理过程。

模型可以提出少量候选，但不要求每个任务固定多次模型调用。简单任务使用同一次上下文完成方案与规范；复杂任务再分步。

### 3. 数据准备

首版由任务 Agent 使用现有 Python 工具完成必要的清洗、连接和统计，再注册可视化数据视图。模块记录输入版本、执行来源、转换说明和输出哈希。

已有聚合结果不得重复聚合。小型展示变换可以采用已支持的 Vega-Lite transform，但要形成显式计划并与字段校验器一致；超出校验器能力的表达式先拒绝或转为已登记的预计算视图。

### 4. 规范生成与统一主题

Agent 使用 Vega-Lite 的 mark、encoding、transform 和 params；模块提供受支持图表模板及简洁示例，帮助选图和编码。

主题策略覆盖字体、标题层级、背景、网格、间距、数字格式及类别颜色注册表。相同语义类别的颜色按项目级键固定，不依赖每张图的数据出现顺序。主题版本固定；显式单图覆盖单独记录，Agent 不能通过任意内联样式悄悄绕过主题策略。

原生规范的数据入口使用命名数据集，例如 `data: {"name": "chart_data"}`；服务从已登记的数据版本注入真实数据。Agent 不能在规范内另写一份未经登记的统计数值或替换为任意远程 URL。

图表模板分别声明支持的交互：悬停值提示、分组图的图例筛选、散点图的点选/刷选、时间图的范围缩放。工具验证交互行为，不把“渲染成功”等同于“交互已实现”。

### 5. 校验、预览与修订

程序校验：JSON schema、真实字段与变换输出字段、类型兼容性、聚合与单位、排序引用、主题策略、数据版本及编译错误。已声明的模板运行额外规则，例如对数轴的非正值、柱状图截断基线提示、颜色类别过多、过滤后空结果。

对可疑统计或编码产生结构化警告，保留用户合理例外；不得通过删除难以展示的行来偷偷“修好”图表。合法的空结果显示明确空状态。

渲染工具返回交互预览引用、PNG 预览、编译日志和质量报告。Agent 必须在具备图像读取能力时实际读取预览，检查文字遮挡、图例、颜色、布局和信息重点；通过宿主图像工具或单独配置的多模态接口读取。若模型/网关不支持图像输入，记录 `visual_review: not_performed`，不能宣称视觉审查通过。

首版建议最多两次自动修订，即初稿后最多再生成两个候选版本；预算可配置。仍未解决的问题明确展示，用户可保留带警告的图表或继续指导。通过程序检查或模型视觉审查均不等同于人工确认了分析正确性。

## Agent 工具接口

| 工具 | 输入 | 关键返回 |
| --- | --- | --- |
| `dataset.register` | 文件与来源信息 | dataset_id、版本、哈希 |
| `dataset.inspect` | 数据 ID/版本、需要的字段或查询范围 | schema、画像、样本及统计范围 |
| `chart.create` | 数据视图、分析目标、设计决定、原生 spec | 草稿 ID/revision、校验结果 |
| `chart.validate` | 草稿版本 | errors、warnings、对应字段路径 |
| `chart.preview` | 草稿版本 | render_id、图像路径、交互视图、实际渲染 manifest |
| `chart.get` | 图表 ID/revision | 最新文档、人工覆盖、修改摘要 |
| `chart.patch` | base_revision、局部修改、依赖版本、请求 ID | 新版本或冲突详情 |
| `chart.publish` | 图表版本、对应预览与审查记录 | 不可变产物版本及质量状态 |

这些工具不负责调用一个隐藏的模型改写 Agent 意图；均返回结构化结果。图表方案和视觉意见由任务 Agent 提交。完整规范变更和局部修改都保存版本，不原位覆盖已发布产物。

## 文档与产物

外层 `ChartDocument` 管理模块信息，内层保存原生 Vega-Lite 规范。例如以下只是结构示意：

```json
{
  "schema_version": "chart-document/1.0",
  "chart_id": "chart_meeting_counts",
  "revision": 1,
  "goal": "比较不同会议类型的数量",
  "data_ref": {"dataset_id": "meeting_counts", "version": 3, "hash": "..."},
  "theme_ref": {"id": "analysis-default", "version": 1},
  "design": {"task": "comparison", "rationale": "类别数量比较，使用共同基线"},
  "spec": {
    "$schema": "https://vega.github.io/schema/vega-lite/v6.json",
    "title": "各类会议数量",
    "data": {"name": "chart_data"},
    "mark": "bar",
    "encoding": {
      "x": {"field": "meeting_type", "type": "nominal", "title": "会议类型"},
      "y": {"field": "meeting_count", "type": "quantitative", "title": "会议数量"},
      "tooltip": [
        {"field": "meeting_type", "type": "nominal"},
        {"field": "meeting_count", "type": "quantitative"}
      ]
    }
  },
  "human_overrides": [],
  "quality": {"validation": "pending", "visual_review": "not_performed"},
  "provenance": {"session_id": null, "source_event_ids": []}
}
```

manifest 记录数据、主题、源 spec、最终有效 spec、compiler/runtime、字体及视窗尺寸的版本/哈希；审查绑定具体 render_id，旧图的审查不能套到新图。

存储建议：

```text
charting.sqlite3
assets/datasets/<dataset_id>/<version>/data.json
assets/datasets/<dataset_id>/<version>/profile.json
assets/charts/<chart_id>/<revision>/document.json
assets/charts/<chart_id>/<revision>/effective.vl.json
assets/charts/<chart_id>/<revision>/compiled.vg.json
assets/charts/<chart_id>/<revision>/preview.png
assets/charts/<chart_id>/<revision>/quality.json
assets/charts/<chart_id>/<revision>/manifest.json
```

图片用于审查和导出，交互页面根据指定版本的数据和规范重建。JSON 文件是数据库状态的版本化导出/快照，不接受 Agent 绕过 API 原位改写权威文档。

## 与 Trace 和后续协作的关系

- 首版单独提供图表工作区，展示数据、目标/设计说明、交互图、检查问题、修改历史。
- Trace 只通过适配器关联 dataset/chart Artifact 与创建、修改操作；沿用原始六类 Event，不为本模块伪造新的底层事件类型。
- Agent 的原始命令仍由 Transcript/Hook 留证；人工修改单独保存用户操作，不伪装成 Agent 工具执行。
- 从第一版就携带 chart_id、base_revision、请求 ID、作者和数据/主题依赖版本，防止未来加入人工编辑时重构权威状态。
- 微调标题、配色、图例等写入原生 spec 或显式覆盖；缩放、hover 等临时浏览状态另存，不默认形成共享文档版本。
- 后续编辑可先做属性面板及自然语言局部修改，再增加直接拖动和冲突提示。数据或图形结构变化可能使旧补丁失效，不能仅因 JSON 路径不同就自动合并。

## 实施顺序与验收

### M1：确定性底座

完成数据注册/画像、文档存储、固定主题、Vega-Lite 校验/编译/预览。用人工规范验证四类图的完整链路，不调用模型掩盖底层问题。

### M2：Agent 从数据生成图表

接入工具、简洁任务指导、模板检索与设计说明。完成 dataset + goal → chart 的创建、交互和发布；错误可回传 Agent 修复。

### M3：检查与修订闭环

接入真实预览读取、程序与视觉问题报告、有限重试、版本比较和用户修改意见。能展示初稿与修订版，明确程序检查、视觉审查和用户确认的不同状态。

### M4：协同编辑扩展

基本属性面板、人工设置保护、局部操作与版本冲突检查；再按需求推进直接操作和多客户端同步。M4 不阻塞 M1～M3 的能力评估。

验收数据集建议先准备 20 个带明确分析目标的任务，覆盖四类图与脏数据/高基数/缺失值/时间解析等情况。人工标注允许的图形和编码、预期统计与不可接受问题，不以某张固定图片作为唯一答案。

基线为当前自由生成方案；对比配置至少区分统一规范/主题、加入数据画像与模板、再加入渲染反馈。冻结相同数据和任务，记录模型、提示、工具和运行环境，检查：

- 数据与统计正确性、字段来源和聚合一致性；
- 选图与编码合理性、是否回答用户目标；
- 首次有效渲染率、交互行为通过率；
- 主题合规率、可读性及人工评审问题；
- 修订成功率、人工设置保留率；
- 模型调用数、延迟和修订次数。

结构、数据、版本和交互的确定性用例要求全部通过；Agent 效果指标先测基线再定提升目标，不预先承诺未经测试的提升百分比。

## 官方依据

- [Vega-Lite 图形规范](https://vega.github.io/vega-lite/docs/spec.html)：JSON 图形语法、schema、图层和多视图。
- [Vega-Lite 参数与交互](https://vega.github.io/vega-lite/docs/parameter.html)：变量、选择、刷选和输入控件绑定。
- [Vega-Lite 配置](https://vega.github.io/vega-lite/docs/config.html)：主题相关的字体、轴、图例、标记与格式配置。
- [Vega-Embed 集成](https://vega.github.io/vega-lite/usage/embed.html)：浏览器嵌入与导出入口。
- [Vega View API](https://vega.github.io/vega/docs/api/view/)：运行、信号、数据和事件 API。
