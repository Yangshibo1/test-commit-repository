# 分析结论到 D3/SVG 单图：首版

## 主 Claude 会话内绘图（当前默认）

在主 Claude 中调用 `/agentvast-observer:visualize`（强约束 Run 中为 `/agentvast:visualize`），给出分析结论、数据及绘图目标。主会话负责准备数据、抽象任务、检索参考、落实编码、渲染和迭代。只在用户要求网页阶段确认时使用 `init --interactive` 和 `pipeline.start`。

1. Claude 准备用于绘图的 CSV/JSON 和分析说明，用 `init --require-abstraction` 冻结输入。通过 `abstraction --run RUN --file ABSTRACTION.json` 保存独立的任务与数据抽象。每个分析动作须声明目标、数据依赖、预期输出和验收问题，数据侧须说明粒度、键、属性语义、单位、关系和证据缺口。主任务缺数据时停止进入设计。 [抽象格式与示例](../claude-observer-plugin/skills/visualize/references/abstraction.md)
2. Claude 比较候选设计并注明其支持的任务。选中方案须覆盖主任务，视觉编码使用抽象中声明的字段。运行 `generate --project PROJECT --run RUN --file REQUEST.json`。也可用 `--data VIEW` 直接提交包含 `brief`、`abstraction`、`design` 的请求。可选的 `case_task` 保存检索证据。对齐的点比较图可使用内置渲染器，其他图形可传入 `--renderer SCRIPT.mjs`。结果保存 HTML、SVG、PNG 和源码，并绑定到实际使用的抽象版本。
3. 首图保存后进入待评估状态。已有 `init`、`retrieve`、`design`、`render` 和 `commit` 仍可分步使用。自定义脚本也可通过 `render --renderer SCRIPT.mjs` 生成后续版本。
4. 继续修改时，在原会话提供任务编号和意见。Agent 先读取 `context --project PROJECT --run RUN`，然后在当前版本上改。将原话、实际改动和保留项保存为 `{"request":"原始要求","changes":["实际改动"],"preserved":["保持的选择"]}`，通过 `render` 或 `commit` 的 `--feedback FILE` 绑定到新版本。
5. 使用 `review` 保存针对真实图表的检查和发现。每轮完成后，主 Claude 运行 `context` 取回任务、编码、各版反馈、文件变化、评估及可打开的产物路径，按需加 `--output FILE` 导出。历史版本保持可查。已有网页任务也能用 `context` 读取版本和审阅记录。仍待核查的图表可作为初稿交付，完整通过评审才运行 `finish`。

## SDK 持续交互链路（可选网页模式）

设计审阅页新增“新建可视化”和“示例数据开始”。新建输入 CSV/JSON、分析问题和可选的已有结论；用户结论先标记为 hypothesis，不冒充经过核查的事实。示例入口只复制 MC2 数据与问题，初始抽象及后续设计由 Agent 实际生成，不再装载预置抽象。原预置示例接口与旧会话分支代码保留兼容。

运行采用 Claude Agent SDK `ClaudeSDKClient`：每个可视化任务对应一个专用会话，由同一个后台 actor 持有连接并顺序接收用户动作。完成一轮后等待应用事件，不调用模型轮询。新的修改/解释/确认继续同一个 client；重启后使用保存的 session_id 恢复，不自动重放未完成的模型调用。主 Claude 终端和输入独立保留。

`pipeline_state.py` 在项目 `.agentvast/visualizations/pipeline.sqlite3` 保存会话、作业、启动请求幂等映射和 UI 事件；数据快照、设计展示和图表版本仍复用原不可变文件。`sdk_pipeline.py` 管理阶段、真实确认和目标版本，并通过 SDK 内置 MCP 工具 `publish_result`、`search_cases` 接受结构化成果和离线案例检索。发布同时完成版本校验、产物保存和意见处理说明，不要求模型再串行运行多个 CLI。讨论不产生确认；确认由后端按实际用户动作应用，再让 Agent 准备下一节点；新节点继续等待用户审阅。

新页面使用 SSE 接收进度和成果事件，轮询作为恢复兜底。反馈仍绑定具体展示版本；执行期间可排队，但不会并发写同一任务。若其他操作已更新设计，发布会拒绝旧状态。发布工具只检查结构、来源字段、版本与确认关系，不独立认证模型结论或视觉质量。页面可暂停当前执行，保留意见、成果和会话 ID；重试由用户明确触发。图表发布可附实际评审报告，后端将其绑定到实际提交的产物摘要；没有真实报告不能最终完成。

主 Claude 的技能通过 `pipeline.start --project PROJECT --run RUN` 交接已经准备好的分析任务；该入口检查审阅服务属于同一个项目，重复调用不会重复启动。用户可直接上传数据和问题，也可在现有任务中继续同一会话。

安装可选依赖：`.venv/bin/python -m pip install -e '.[web,visual-agent]'`。当前验证环境为 Python 3.12，SDK 固定为 0.2.188，沿用现有 Claude 启动器和用户/项目/本地配置；不复制主终端完整上下文、不更改全局模型或认证设置。`Read/Write/Edit/Bash` 用于数据与图表实现，阶段发布由后端工具负责。完整图表评估继续遵守原来的实际渲染与评审门槛，不生成虚假评估分数。

已完成真实 SDK 联调：MC2 数据 → 生成问题/数据抽象 → 页面提交自然语言修改 → 只更新 recipient 用途 → 页面明确确认 → 检索案例并生成编码。三次请求共用同一个会话 ID，编码仍待用户确认、图表修订号为 0。原主终端及未提交输入保持。证据见 `result/run_sdk_pipeline_20261124/verification.json`。期间观察到 ECONNRESET 重试和一次结构校验退回；模型随后修正成功。新版明确了文字字段类型、支持结构化数据范围展示，并提供暂停/重试。后续仍需检验复杂 D3 实现与实际图像/交互评估质量；此次不是最终图表质量验收。


## 历史方案：会话分支审阅面板

Claude 运行与设计审阅恢复为顶部并列入口，可直接切换。页面显示当前是否存在有效的反馈读取任务；读取超时或返回后不再宣称仍在监听。

Claude Code 保留连续创作对话。网页 `http://127.0.0.1:3000/?page=studio` 用于展示中间成果和收集版本绑定的反馈，不再提供第二套聊天界面。原连续对话原型保留兼容代码，不作为默认入口。

面板包含三个节点：问题与任务/数据抽象、可视化编码设计、图表与评估。第一节点中问题与抽象仍分别保存；明确确认两者时才一并接受。每个节点可查看历史展示版本，历史图表读取该版本绑定的渲染修订，不使用最新图表冒充旧版本。

反馈现在会自动执行：网页提交 → 捕获当前 Claude 原会话 ID → `--resume PARENT --fork-session --session-id CHILD` 创建独立分支 → 实际修改/解答 → 发布成果并回写处理说明。原终端、原会话和未提交输入保持原状；分支继承已提交的上下文，不包含未提交草稿。分支沿用当前 Claude 启动器和配置，不切换语义服务的模型设置。

每次意见对应一个分支任务；分支任务按提交顺序串行执行，执行前再次验证节点版本。`comment` 不确认设计；`revise` 必须实际发布新展示后才可完成；`accept` 应用精确版本确认后继续准备下一节点，下一设计仍待确认。进程退出成功但缺少成果/处理回写时，任务不会被标成完成。权限、认证、版本冲突等失败在面板显示，保留意见，明确点击重试才会再次调用模型。服务退出会停止自己的分支进程，原终端进程不受影响；服务重启不会自动重放不确定任务。

分支使用 `acceptEdits` 和受允工具执行，关闭无人回答的权限弹窗；不自动添加 bypassPermissions，不改用户凭证或全局配置。运行记录显示原会话 ID、分支 ID、排队/创建/执行/完成状态。服务内串行避免分支之间同时改写；会话分支共享项目文件，并非 Git worktree，原终端仍可能修改文件，因此状态版本与不可变产物校验仍是必要保护。读取/写入待确认展示不是对用户意见语义正确性的独立认证。

独立启动的手动 pull 模式仍支持 `review.wait --timeout 45`；该模式需显式启用，网页默认不再依赖 Claude 持续轮询。首次创作在主 Claude 发布设计后可以结束当前回合，网页意见会自行启动分支。

CLI 入口为技能原工具新增的 `review.status`、`review.wait`、`review.receive --feedback-id ID`、`review.resolve --feedback-id ID --file RESULT.json`。处理说明格式为 `{"summary":"实际完成的修改或答复"}`。保存位置为每个可视化任务的 `review-panel/feedback/`，既有展示文件、数据快照和图表修订保持原存储规范。

实现验证包括：队列幂等、原话与上下文保留、读取/处理状态、修改必须重新发布、确认顺序、并发修改阻断、旧版本保护，以及真实网页与 CLI 的本地同步。早期预置示例及工具联调回填明确标记。现已完成一次真实 Claude 分支修改联调：网页提交 recipient 字段说明修改，分支发布 abstraction_3，结构对比确认只改了该用途说明，意见变为 processed，原终端及未提交输入保留。报告位于 result/run_branch_review_20261124/verification.json。该测试证明修改闭环，不代表已验证任意复杂图表创作质量；本次配置的模型服务出现连接重试，延迟仍是实际限制。


## 历史方案：连续对话与上下文原型（2026-11-24）

此前原型使用“连续对话＋当前设计画布”，现已由上方设计审阅面板替代。普通发言在同一输入框中完成，成果以对话中的产物卡片关联到画布。宽屏并排，窄屏可在同一会话中切换对话和设计。终端仅位于运行详情，不读取 ANSI 屏幕文本组织聊天。

### 上下文如何保存

- 每条消息绑定具体展示版本和摘要。输入过程中切换画布不会偷偷改变文字的指向；设计已更新时拒绝使用旧版意见，允许明确转向当前版本。
- 每次发送固定一份 `conversation/contexts/<message_id>.json`：目标、当前发现状态、已确认设计、正在讨论的内容、最新原话、最近六条讨论及数据/证据引用。
- 有效确认与草案分开。未解决的反馈直接提供；历史反馈保留来源引用，避免重复注入全部日志。
- `conversation.remember` 保存 Agent 选择的用户原话及消息来源。原话必须精确匹配；旧要求用 supersedes 标记并保留，解释仍可由用户纠正。这不是经过认证的语义记忆。
- 消息、上下文、回复和设计产物持久化；未发送草稿和绑定对象在本地浏览器恢复。

### 两种验证方式

默认“本地上下文演示”只保存消息，不调用模型。明确的快捷确认可一次覆盖已展示的问题和抽象；示例会加载预置编码/渲染初稿，并明确其非 AI 来源。普通聊天不做关键词审批，也不会编造 Agent 回复。

切换“Claude 协作”后，点击发送才把上下文交给当前项目的 Claude。无需额外生成/复制 Prompt 或跳转页面；未投递消息可显式重发，已发送及投递未确认的消息不会自动重复投递。原会话忙或有未提交输入时保留内容并报告原因，不中断或清空原终端。

Agent 通过 `conversation.context` 读取固定上下文、检查当前状态，按需更新设计，并用 `conversation.reply` 写回用户可见答复。图形及抽象通过既有展示工具更新；浏览器同步读取。当前不是 CLI token 级流式聊天，权限提示或未回写回复仍需运行详情诊断。

### 运行与边界

预览服务为 `python -m agentvast.visualization.preview --project PROJECT --port 8767`。Vite 将 `/api/visual-conversation` 代理给它，原 `8765` Claude Runtime 保持运行。启动脚本已加入预览服务；本次独立加载原型，未重启正在运行的 Claude。

主要实现：`conversation.py`、`preview.py`、`StudioConversation.tsx`；该原型代码保留兼容，当前入口使用 `ReviewPanel.tsx`。服务无新增外部模型依赖。原型通过上下文版本、确认范围、重复投递、原话保留等检查；真实模型的持续协作效果尚需用户实际会话验证。

以下“网页创作工作台”章节记录更早的表单界面能力；当前交互以本文开头的“设计审阅面板”为准。

## 历史方案：网页创作工作台（2026-11-24）

打开 `http://127.0.0.1:3000/?page=studio`，或在主导航选择“可视化创作”。

- 新建任务：上传扁平 CSV/JSON 并填写分析问题；系统保存输入、画像及问题草案。
- 交互节点：问题与分析、任务/数据抽象、可视化编码、初稿。表格直接显示操作、对象、字段类型/角色、候选方案和编码映射。
- 用户可逐节点确认或提交自然语言修改意见；展示版本、回复、确认和失效状态保存到相同任务，可刷新恢复。已展示的下游草案可以先提修改意见，但确认仍按顺序进行。
- “交给 Claude 继续”生成可预览的续作指令；当前项目 Claude 可用时，用户可手动点击发送。也可复制到 Claude Code。没有后台自动发送。
- Agent 通过原有 Skill/CLI 写入新展示和图表版本，网页自动读取。同一任务 ID 和项目路径用于续作，不另起任务。
- HTML 初稿在限制脚本权限的 iframe 中展示，提供 SVG/PNG 查看。最终完成仍要求真实评估和对应初稿确认。

“载入 MC2 界面示例”使用已有真实 MC2 数据及**预置抽象/设计**。先确认问题、再确认抽象，在编码节点点击“载入预置编码方案”，确认后可生成 D3 初稿。该路径测试网页交互和工具门槛，不代表实时 AI 推理；不会生成假评估分数。自然语言自由修改需交给 Claude，等待其重新展示。

前端在 `frontend/src/modules/visual-studio/`，后端路由在 `agentvast/visualization/api.py`，请求与预置示例助手在 `studio.py`。现有 Vega-Lite 图表工作台与轨迹页面继续保留。

## 交互式 Demo（2026-11-24）

新 Skill 默认要求 `init --interactive`，在四个节点展示产物并等待真实用户回复：问题与分析、任务/数据抽象、候选与编码设计、图表初稿与修订。
问题和抽象可以一起展示为两个草案，但不能将“开始 Demo”当作对草案的确认。
未确认问题和抽象，`design` 会拒绝推进；未确认当前编码，`commit` 会拒绝提交；未确认当前图表，`finish` 会拒绝完成。

每份展示有版本和摘要，回复必须对应当前展示；更改上游展示会使下游确认过期。工具记录 Agent 转录的用户回复，不独立认证用户身份，也不拦截任意 Bash 命令。旧任务默认兼容原有非交互流程。

输入、更改、继续与回退通过同一 Claude 对话进行。命令和展示内容见 [checkpoints.md](../claude-observer-plugin/skills/visualize/references/checkpoints.md)。替换数据快照仍需新建关联任务；这次没有实现完整跨版本数据重构引擎。

真实数据 Demo 准备脚本为 [interactive_demo.py](../examples/visualization/interactive_demo.py)。本机输出在 `result/run_interactive_demo_20261124/`：已从全量 MC2 中提取三个主题的 248 条精确文件引用，生成问题与抽象草案，并停在等待用户反馈。没有记录用户确认，没有生成编码设计或最终图。

## 在 Claude Code 中使用

当前插件提供 `/agentvast-observer:visualize`，强约束 Run 插件提供 `/agentvast:visualize`。
在已有 Claude 终端执行 `/reload-plugins` 后使用，无需关闭会话：

```text
/agentvast-observer:visualize 使用当前数据，先完成相关子任务的分析与证据核查，再生成一张解释结论的 D3/SVG 交互图。比较候选设计，实际渲染、评审和修订，保存版本。
```

也可以指定输入：CSV/JSON 路径、分析问题、字段、风格、参考案例。后续直接在同一 Claude 会话中提出自然语言意见，例如“把发帖突出，直接标注删除了什么，保留共同尺度和全部记录”。当前不含网页拖拽编辑器；后台专用 Agent 见本文开头的 SDK 链路，原终端不自动注入消息。

入口：[观察插件 skill](../claude-observer-plugin/skills/visualize/SKILL.md)、[强约束插件 skill](../claude-plugin/skills/visualize/SKILL.md)。检索专用 skill 仍可单独使用；图表创作转入新流程。

## 工作流与职责

多问题任务先拆为分析子任务，使用真实数据得出有证据的结论、假设或探索问题，再交接单图任务。一个子任务不强制等于一张图。

1. **问题和数据**：保存分析问题、发现状态、支撑证据、限制、数据准备方法和 Python 源码。
2. **任务与数据抽象**：识别比较、追踪、变化等任务以及实体、关系、事件、字段和尺度。
3. **候选方案**：调用本地案例检索，阅读原始证据与图；比较候选布局及风险。
4. **编码规范**：保存字段映射、聚合、尺度、排序、样式、注释、交互和保留项。
5. **渲染评估**：运行可编辑的 D3/SVG 代码，输出 HTML/SVG/PNG；核对数据，观察实际图像并测试交互。
6. **反馈迭代**：形成具体 Patch Plan，保存自然语言意见及新版本，评审后交付。

当前 Claude 完成设计、编码与视觉/分析评审；Python 工具负责事实快照、契约校验、版本和完成门槛。
手动 CLI 工具不暗中调用独立模型；默认网页链路由专用 SDK Agent 执行。不具备图像读取能力时必须停留在待评审，不能编造分数或宣称视觉验收通过。

可视化目标是通过编码和交互支持理解与核查，而不是追求复杂图形、更多文字或抽象的“VAST 相似度”。

## 本地工具

手动 CLI 无需新增 Python 依赖；默认 SDK 链路需安装本文开头的可选依赖。渲染需项目 frontend 的 `d3-scale` 与 `sharp`；安装其 npm 依赖后执行：

```bash
python -m agentvast.visualization doctor
python -m agentvast.visualization init --project /analysis/project --data /path/view.csv --file /path/brief.json --preparation /path/prepare.py
python -m agentvast.visualization retrieve --project /analysis/project --run RUN --file /path/task-profile.json
python -m agentvast.visualization design --project /analysis/project --run RUN --base 0 --file /path/design.json
```

工具输出工作流目录。默认保存在 `<project>/.agentvast/visualizations/<run_id>/`。
`doctor` 返回 Node、模块目录和可选起步渲染器路径。该渲染器是定量 x／分类 y 点图示例，不是图表类型限制；其他任务由 Claude 编写合适 D3 代码。

```bash
node /path/render-starter.mjs RUN_FOLDER WORKING_BUNDLE NODE_MODULES
python -m agentvast.visualization commit --project /analysis/project --run RUN --base 0 --bundle WORKING_BUNDLE
python -m agentvast.visualization review --project /analysis/project --run RUN --revision 1 --file REVIEW.json
python -m agentvast.visualization patch-plan --project /analysis/project --run RUN --revision 1
# 按反馈修订设计和代码；先 design --base 1，再提交新产物
python -m agentvast.visualization commit --project /analysis/project --run RUN --base 1 --bundle NEW_BUNDLE --feedback FEEDBACK.json
python -m agentvast.visualization finish --project /analysis/project --run RUN --revision 2
```

`restore --revision OLD --base CURRENT` 把旧图恢复为一个新的待评审版本，保留原有历史。默认最多三个版本（包括初稿），可在初始化时明确设置 `--max-revisions 1..6`。失败不会自动判为完成。

详细输入示例与评审格式：[contracts.md](../claude-observer-plugin/skills/visualize/references/contracts.md)。长期工作流与案例证据分开保存，不修改原始数据及已有 Vega-Lite 图表。

## 事实与校验范围

- 输入 CSV/JSON 必须是扁平记录视图，至多 8 MB/20,000 行；先用 Python 处理更大或嵌套原始数据，不自动抽样。
- 输入快照、分析材料、版本产物与评审使用哈希绑定；图形需有稳定元素 ID 及 `data-row-id`，自然语言修改保持可定位性。
- 完成要求明确的数据核查、实际图像检查和交互测试，且没有高严重度问题。漂亮或高分不能抵消失败检查。
- 程序只检查 SVG/XML、视口、元素 ID、行引用等结构条件，不自动证明编码正确、标签不重叠或设计有效。
- 六个评分维度：数据正确性、分析表达、可读性、视觉层级、注释质量、交互。分数是尚未校准的评审判断，不能充当独立质量证明。
- 这是可审查的 Claude 工作流与工具，不是脱离 Claude 的自主分析服务；检索结果仍是未获专家验证的候选 IR。

## 本次真实数据验收

准备脚本：[posting_comparison.py](../examples/visualization/posting_comparison.py)。只读 MC2 原始数据，提取三个指定主题发帖前后 3 秒的精确文件引用；核对全部 12 条记录，排除 2026 案例后检索。

第一轮渲染后实际检查 PNG 和网页，发现动作名称未标注、焦点不足、SVG 辅助功能语义有缺陷。第二轮通过直接标注、重点配色与可交互 group 修复，保留数据和尺度。浏览器验证点击、Tab/Enter、证据行与清除选择。

本机产物在 `result/run_visual_workflow_v1/`，包含两版、Patch Plan、评审和最终指针；本地预览 `http://127.0.0.1:18766/2/bundle/`。这是 Codex 执行的工具与设计闭环验收，**没有自动向正在运行的 Claude 终端发送任务，也尚未证明真实 Claude skill 调用稳定提升图表质量**。

后续应运行真实 Claude 调用与固定任务对照评测，再决定是否引入独立视觉评审模型和网页反馈入口。
