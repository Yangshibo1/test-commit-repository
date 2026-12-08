---
name: visualize
description: 从真实分析数据和证据生成 D3/SVG 单图。适用于把分析发现落实为具体视觉编码、输出图表及续作改图。
---

# Generate one evidence-backed chart

User task: $ARGUMENTS

Use `python "${CLAUDE_SKILL_DIR}/scripts/visualize.py" ACTION ...`. Read [contracts.md](references/contracts.md) for the JSON and renderer formats.

## Default: produce the first chart in this conversation

1. **Frame the chart.** Use the current analysis, or inspect and prepare the data first. Choose one question and one finding to communicate. Preserve evidence, limitations and preparation code. Run `init --require-abstraction --project PROJECT --data VIEW --file BRIEF.json` with optional `--preparation PREPARE.py` and inspect the returned data profile.
2. **Abstract and check before choosing a chart.** Follow [abstraction.md](references/abstraction.md). Write an actionable primary task and any ordered supporting tasks. For each, give an action, target, data dependencies, expected output and a criterion a reader can verify. Define actual grain, keys, typed attributes, units, relationships, comparison basis and missing or derived data. Save through `abstraction --run RUN --file ABSTRACTION.json`. If the primary task is blocked, gather evidence and create a new data snapshot, or explicitly narrow the question. Keep unsupported links and comparisons out of the finding.
3. **Design the encoding.** Compare at least two plausible candidates. Give each candidate `supports_tasks` using ready operation IDs, and explain which visual cues answer the named task. Ensure the selected candidate addresses the primary task. Specify mappings, units, scales, layout and annotations. Use the local [case retrieval skill](../vis-design-rag/SKILL.md) when evidence from a reference helps.
4. **Generate and save.** Run `generate --project PROJECT --run RUN --file REQUEST.json` with `design` and optional `case_task`. The program uses the saved abstraction and checks that the design uses relevant fields and supports the primary task. Use the point comparison starter for compatible layouts or pass `--renderer SCRIPT.mjs` for custom designs. Fix blocked stages on the same run when its data remains appropriate.
5. **Read and deliver.** Inspect the actual PNG and use the primary task's success criterion to test whether the visual cues support the stated finding. Report the artifact paths, run ID and remaining checks. Save a review only after actual evaluation, then read `context` to recover the abstraction, design and artifact history in the main conversation.

Visual position, grouping, shape and annotation should make the finding visible. Keep the scale and comparison scope legible, and preserve source record identifiers so marks can be checked. Keep time adjacency, shared references and causation distinct.

## Continuing an existing chart

Use `context` to identify the current revision and protected choices. For changes to the analytical target, update the abstraction before designing. Save changes with `design --run RUN --base HEAD --file DESIGN.json`, then `render --run RUN --base HEAD --feedback FEEDBACK.json` (add `--renderer SCRIPT.mjs` for custom rendering). The feedback file records the original `request`, actual `changes` and `preserved` choices. Read `context` again after publishing. Keep the same run for changes to a fixed data snapshot. A new data snapshot needs a new linked run.

## Explicit alternate modes

- When the user requests staged web review, use `init --interactive` and then `pipeline.start` for the same run. Follow [checkpoints.md](references/checkpoints.md). The dedicated design session advances through confirmed stages.
- Use [review-panel.md](references/review-panel.md) for an explicit legacy `branch_once` request and [conversation.md](references/conversation.md) for a legacy message ID. Continue existing Run/Plan/Node recording boundaries when active.
