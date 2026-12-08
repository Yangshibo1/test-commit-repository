# 设计案例 RAG 首版

## 在 Claude Code 中使用（2026-11-17）

Web 终端原有 `--plugin-dir claude-observer-plugin` 加载方式不变。该插件现提供 `/agentvast-observer:vis-design-rag`；强约束 Run 的 `claude-plugin` 也提供相同工具，命令为 `/agentvast:vis-design-rag`。

在当前 Claude 终端运行 `/reload-plugins` 后，输入：

```text
/agentvast-observer:vis-design-rag 使用当前 MC2 数据检索可借鉴的设计，读取相关原文和图，先给出适配方案，暂不写代码。
```

新启动的 Web Claude 会话会沿用已有启动参数加载插件。如果不是从 AgentVAST 启动，可以手动 `claude --plugin-dir /absolute/repository/claude-observer-plugin`。当前已安装 CLI 为 2.1.314；不要为了加载此工具终止正在执行的任务。当前接入已做插件/技能格式检查和本地工具测试，未自动往用户运行中的终端发送测试指令。

技能中的脚本通过 `${CLAUDE_SKILL_DIR}` 定位，不依赖 Claude 的工作目录。目录通过源码相邻的案例库自动定位，或用 `AGENTVAST_DESIGN_RAG_ROOT`、`AGENTVAST_DESIGN_LIBRARY_ROOT` 指定。无需新建向量数据库或配置新的模型密钥。可手动检查：

```bash
python -m agentvast.design_cases status
python -m agentvast.design_cases search --query "temporal communication patterns detail inspection" --exclude-year 2026 --output retrieval.json
python -m agentvast.design_cases evidence --view "VIEW_ID" --output evidence.json
```

`search` 支持 `--task TASK.json` 输入完整 TaskProfile，也支持重复 `--query` 和受控标签。`evidence` 返回完整候选 IR、对应原始 PDF、逐页文本与 PNG 的绝对路径，并重新检查源文件哈希。纯中文词无法被当前英文全文索引有效检索，技能指导 Claude 将分析意图抽象为英文查询。

日常链路是：**当前 Claude 理解目标 → 本地检索 → 当前 Claude 读证据 → 当前 Claude 写方案并实现**。`status/search/evidence/profile/validate-plan` 不调用外部模型；实验用 `extract/adapt` 命令仍会明确调用单独配置的语义 API，只在用户要求重建或做该实验时使用。接入没有新增 Hook、扩大工具权限或自动修改现有会话。

首版实现：有证据的候选 View IR → SQLite FTS5 BM25 + 结构化标签匹配 → RRF 合并 → 按作品限制重复候选 → 真实数据画像 + 模型适配说明。当前没有 Embedding，也没有单独的模型重排序器；适用性判断在最终适配请求中批量完成。

## 数据与运行

离线材料位于相邻 `VAST_All_Case_Libraries_v0.1-v0.3/vast_design_case_library_v0_4`。派生 IR、索引及逐论文提取结果位于 `vast_design_rag_v0_1`。二者分开保存，原材料库及其完整性清单不变。目录名 v0_1 表示首版实验包，内部流水线版本为 design-rag/0.2。

```bash
python -m agentvast.design_cases extract --library /absolute/offline-library --root /absolute/rag-library --limit 6
python -m agentvast.design_cases retrieve --library /absolute/offline-library --root /absolute/rag-library --task /absolute/task.json --output /absolute/retrieval.json
python -m agentvast.design_cases adapt --library /absolute/offline-library --root /absolute/rag-library --task /absolute/task.json --output /absolute/adaptation.json
```

提取和适配使用现有 SemanticConfig 的连接配置（此次为 gpt-6.1-sol / medium），使用独立的设计任务提示，不复用日志语义分析系统提示词。只发送公开论文文本和数据结构、聚合统计，不发送原始事件内容。不向 Claude 终端投递消息。检索、原文校验和数据画像不调用模型。

## 候选 IR 与证据

每个视图包含 title、task_tags、data_shapes、mechanisms、data_requirements、layout、encodings、interactions、limitations、evidence。标签使用代码中的固定词表。布局、编码和交互分别要求证据定位；需求、任务标签、机制标签和限制条件标记为模型推断。

原始 PDF 的双栏文本会打断句子。初次要求模型复述摘录时产生了大量匹配失败，失败原始结果保存在实验目录的 initial_extractions。当前改为程序把每页文本标准化并切为编号片段，模型引用片段 ID，程序回填真实原文；未知 ID、无依据的字段或不合法标签会隔离到 rejected。

片段精确匹配及哈希只验证引用可定位，不证明字段解释被原文充分支持。所有视图均为 `model_candidate_not_expert_verified`。未加入 VLM 图像识别、源码语义抽取或专家语义复核。mechanisms.json 是受控标签到视图的倒排索引，尚不是独立验证的通用机制知识库。

## 检索及防泄漏

TaskProfile 包括用户目标、英文抽象检索查询、任务/数据结构/机制标签、真实数据画像、明确的排除赛题组。排除列表在普通使用时可显式为空，评测必须设置目标赛题隔离。首版不自动将任意中文查询转换为英文；当前测试查询和任务抽象由当前 Coding Agent 明确编写。

BM25 多查询结果与结构化匹配排名通过 RRF 合并；单个作品最多占两个候选。已排除案例在排名前移除，避免占据候选名额。原文文本和 PDF 的 SHA-256 在使用前重新校验。模型适配时检查视图 ID、机制标签、证据引用及字段绑定；数据要求能否真正实现仍需后续代码验证。

此次测试使用当前 MC2 的 185,147 条真实事件生成程序画像。整个 2026 年作品都排除，知识来源仅为 2023–2025 的六篇论文。未读取 2026 年参考论文来生成设计意见。测试目标仅为检索和适配链路，不包含生成最终图表、交互测试或完成 MC2 分析。

## 当前能力边界

- 尚未证明 RAG 提升了生成质量；需 B0/B1/B2/B3 对照与独立相关性标注。
- 固定词表、任务标签与“每作品两个候选”只是首版可审查策略，未经过系统调参。
- 当前检索不根据缺失数据硬性拒绝候选，由适配说明提出限制；尚不能把“返回了候选”视为“可以直接实现”。
- 实验选取 6 篇材料可用的论文，存在选择偏差；仅能作为端到端冒烟测试。
- 下一步优先审查 IR 的语义忠实度与粒度，再评估跨领域召回、任务覆盖重排、Embedding 和实际图表实现。
