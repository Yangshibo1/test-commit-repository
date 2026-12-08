# 图表工作台：Dataset → Chart 首版

2026-11-12，功能分支 `feature/dataset-to-chart`。原 Trace V1 快照保留在 `trace-v1`。

## 直接试用

启动现有 Web 前后端，打开 `http://127.0.0.1:3000/?page=charts`，或点击第五个入口「图表工作台」。

1. 导入 UTF-8 CSV / JSON 记录数组，或点击「载入示例数据」。示例明确标记为演示，不用于替代真实数据。
2. 填写分析目标。展开「先用模板试画」，选择图表、横纵轴、颜色及统计方式，即可先体验交互和统一主题；此入口不调用模型。
3. 修改标题、基础色、字号、图例位置或交互，保存为新版本。标题编辑会默认启用「保留人工标题」。类别配色由项目颜色表维持稳定，基础色用于无颜色编码的图表。
4. 查看历史版本，或导出 PNG、SVG、最终有效 Vega-Lite JSON。导出始终对应已保存版本，本地未保存设置会在预览区标明。

数据文件上限为 8 MB / 20,000 行 / 64 列，字段值只能是标量或空值。超限会返回提示，工具不会暗中丢弃或抽样数据。先由分析代码生成合适的数据视图后，再登记绘图。

## 让 Agent 从数据生成图表

在「Claude 运行」页启动当前项目的 Claude，等待其空闲。返回图表工作台，选数据、写目标、点击「让 Agent 设计图表」；检查完整 Prompt 后发送。已有图表可填写「让 Agent 继续改进」，点击「预览修改 Prompt」。

模块将数据 ID、真实字段、当前图表版本和人工保护设置放入 Prompt，指导当前任务 Agent 使用专用工具。Agent 检查画像、执行必要的数据准备，生成原生 Vega-Lite JSON，工具校验后实际编译、绘制并存储。工作台每 2.5 秒刷新目录，已选图表有新版本时自动加载；有未保存人工修改时保留表单并提示冲突。

绘图仍由当前 Claude 编排，不另起一个隐藏模型，也不使用 Trace 语义分析模型来代画图。无 Claude 连接时仍可用模板和人工编辑，并可复制 Prompt；直接发送仅允许项目匹配、Agent 空闲且终端无待提交输入的会话。首次启动但尚未有可确认的 Turn 时，可以先在 Claude 中正常对话，或复制 Prompt 到终端。

工具向 Agent 返回实际 PNG/SVG 路径。提示要求宿主具备读图能力时打开预览，并限制初稿后最多两次自动修订。这是 Agent 指导约束，尚无独立视觉审查模型及强制修订预算调度器。当前质量字段如实记录 `visual_review: not_performed`，不会把编译成功当作视觉审查通过。

## Agent 工具

从已安装 AgentVAST 的 Python 环境调用；CLI 可独立于 Web 使用：

```bash
python -m agentvast.chart_cli --project /absolute/project dataset.register --file /absolute/data.csv
python -m agentvast.chart_cli --project /absolute/project dataset.inspect --dataset data_ID
python -m agentvast.chart_cli --project /absolute/project chart.create --payload-file /absolute/request.json
python -m agentvast.chart_cli --project /absolute/project chart.get --chart chart_ID
python -m agentvast.chart_cli --project /absolute/project chart.patch --chart chart_ID --payload-file /absolute/patch.json
python -m agentvast.chart_cli --project /absolute/project chart.preview --chart chart_ID
python -m agentvast.chart_cli --project /absolute/project chart.publish --chart chart_ID --revision 2
```

创建请求包含 `dataset_id`、`goal`、`design`、`spec`、`interactions`。修改请求包含 `base_revision`、唯一 `request_id`、`changes`、`note`。相同请求 ID 重试相同操作只产生一个版本；旧版本提交返回冲突。Agent 不可解除人工样式保护，须读取最新文档继续修改。

原生源规范支持 `mark: bar/line/point/rect` 与受支持字段编码；数据入口固定为 `data: {"name":"chart_data"}`。工具注入注册的真实数据、主题和交互参数。首版不接收源规范内的 `datasets`、远程 URL、任意 `transform`、`params`、`config` 或分层图；清洗、连接和复杂统计先通过真实代码完成，再注册结果。

交互包含 tooltip、select、zoom、legend。点选和图例筛选首版分开启用；缩放要求连续型 x/y；图例筛选要求离散 color 字段。聚合图表按展示分组选中，不将汇总标记冒充原始数据行。

工具指导见 `claude-observer-plugin/skills/charting/SKILL.md`；Web 生成的任务 Prompt 也包含必要工具说明，无需依赖宿主是否加载了该技能。

## 运行环境与保存位置

在源码仓库安装 Python Web 依赖，并在 `frontend` 执行 `npm ci`。当前 Vega-Lite/编译预览要求 Node.js 22.12+（或兼容的更新稳定版），Python 后端需要能找到 Node；可通过 `AGENTVAST_NODE` 指定绝对路径。本机已配置的 Codex Node 路径也会被检测。锁文件固定 Vega-Lite、Vega、Vega-Embed、Ajv 和 sharp 版本。

模块当前依赖源码仓库中的 `frontend/scripts/chart-render.mjs` 及前端依赖，尚未打包成独立 Python wheel 的完整绘图运行时。首次使用新依赖后需重新安装前端依赖并构建。

默认保存到 `<分析项目>/.agentvast/charting/`：

```text
charting.sqlite3
datasets/<dataset_id>/data.json
datasets/<dataset_id>/profile.json
charts/<chart_id>/<revision>/document.json
charts/<chart_id>/<revision>/effective.vl.json
charts/<chart_id>/<revision>/compiled.vg.json
charts/<chart_id>/<revision>/preview.png
charts/<chart_id>/<revision>/preview.svg
charts/<chart_id>/<revision>/manifest.json
```

SQLite 是文档权威状态，文件是版本化产物。数据快照按内容哈希登记，图表修订不覆盖旧版本；「发布」标记一个本地版本，不向外部平台上传。临时 hover/缩放不创建文档版本。CLI 支持 `--root` 指向独立存储。

API 位于 `/api/charting`，与现有 Trace 的采集和语义分析入口并行。Agent 的实际 Bash/写文件仍由现有 Transcript/Hook 观察；本模块暂未将 ChartDocument 单独接入 Trace 的产物编号目录。

## 验证与后续范围

已用真实编译器和渲染器验证四类图的 SVG/PNG、实际数据注入、类别颜色稳定、版本冲突、重复请求、人工设置保护；运行时测试覆盖点选、聚合分组选中、缩放域变化和图例选择。网页实际验证导入、创建、改标题、版本切换和点击图形。当前没有为验证而发送真实 Claude 绘图任务或调用额外模型。

下一步用真实分析任务评估 Agent 选图与统计表达质量，再补充视觉审查记录、数据变换血缘、直接图形操作及多客户端编辑。总体设计与能力评估方案见 [DatasetToChartVegaLiteV1.md](DatasetToChartVegaLiteV1.md)。
