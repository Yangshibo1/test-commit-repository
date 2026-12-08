# Workflow request contracts

All request arguments are UTF-8 JSON files. Paths to evidence are absolute local paths. Commands accept `--project`, `--run`, and `--output`; `status` exposes the current head/digest. Nothing calls an external model automatically.

## Generate a first chart

`generate --project PROJECT --data VIEW --file REQUEST.json` accepts a JSON object with a `brief`, structured `abstraction` and `design`. See [abstraction.md](abstraction.md) for the task/data contract. With `--run RUN`, a saved abstraction may be reused and the brief can be omitted. In the structured flow each design candidate also declares `supports_tasks`. An optional `case_task` uses the same local retrieval request as `retrieve`. The selected candidate must declare `"renderer": "point-comparison-starter"` or the command must include `--renderer SCRIPT.mjs`.

A custom renderer is a self-contained local Node module. It receives three arguments after the script name: a directory containing `brief.json`, `data.json` (with `__row_id`) and `design.json` (with the design under `spec`), an output directory, and the project `node_modules` path. Write `index.html` and `chart.svg` to the output directory. The workflow derives the PNG from that SVG and saves the executed script with the artifacts. Preserve stable element IDs and valid `data-row-id` bindings.

When generation fails after creating the task, the error contains the stage and run ID. Use the corrected request with `--run RUN` instead of `--data` or `--preparation`. This preserves the original input and avoids creating a second task.

## Brief: completed analysis → visualization task

```json
{
  "subtask_id": "q1-repeat-pattern",
  "question": "Do the three posting episodes share a local sequence?",
  "finding": "Three episodes contain delegation at -2s and deletions at +1s and +2s around posting.",
  "finding_status": "supported",
  "data_preparation": "Exact structured file references; relative seconds = when minus the topic posting time; preserve event IDs.",
  "evidence": [{"path": "/absolute/raw.json", "locator": "events[id=373893,373902,373909,373913]"}],
  "limitations": ["Selected episodes are not a normal baseline; temporal order does not establish causality."],
  "requested_fields": ["topic", "relative_second", "action"],
  "style_goal": "Precise, restrained; visually explain the comparison."
}
```

Other finding statuses: `hypothesis`, `exploration`. Sources/hashes and locators preserve provenance, not semantic proof. Flat data views support CSV or JSON record arrays, at most 8 MB/20,000 rows. The tool creates `__row_id` stable within the snapshot. Preserve `prepare.py` for reproducibility.

## Design

```json
{
  "task_abstraction": "Compare the order and timing of typed events across episodes.",
  "data_abstraction": "Nominal episode × quantitative relative seconds × nominal action; one row per event.",
  "visual_goal": "Make repeated order and timing visible without reading raw logs.",
  "candidates": [
    {"id":"C1","chart_family":"aligned event plot","rationale":"Common time scale permits timing comparison.","risk":"Dense equal-time marks may overlap."},
    {"id":"C2","chart_family":"sequence matrix","rationale":"Shows categorical order compactly.","risk":"Hides duration differences."},
    {"id":"C3","chart_family":"interaction network","rationale":"Shows entities and references.","risk":"Timing is difficult to compare."}
  ],
  "selected_candidate": "C1",
  "encodings": {
    "x":{"field":"relative_second","meaning":"Seconds relative to posting","domain":[-3,3]},
    "y":{"field":"topic","meaning":"One row per episode"},
    "color":{"field":"action","meaning":"Event type; redundant shape coding"}
  },
  "layout": "Aligned horizontal episode lanes sharing one linear time axis.",
  "expected_focal_point": "Posting at zero followed by file deletions.",
  "transformations": ["No further aggregation; use the frozen analysis view."],
  "annotations": [],
  "interactions": ["Click/focus a mark to inspect event ID and source fields; clear selection."],
  "preserve": ["Common relative-time scale", "All source event IDs", "No causal arrows"],
  "style": {"accent":"#e36749","background":"#fbfaf6"},
  "case_grounding": [{"view_id":"EXACT_RETRIEVED_ID","evidence_indices":[0],"adaptation":"Adapt source time alignment to posting-relative episode lanes."}]
}
```

If no retrieved source can be used, `case_grounding: []` and a specific `no_case_reason` are required. Never invent a view ID. The selected view's original cited text and image must be inspected before claiming design transfer.

`style` is renderer-specific. The optional starter expects numeric x/category y; it supports width, height, title, subtitle, title_size, background, accent, palette, zero_label, tick_suffix, footnote. Do not use it unchanged for unrelated tasks. Adapt the drawing code for a different design. Annotations in the starter use `{x,group,text,offset,align}`.

## Review

Read the committed PNG, test the HTML, check data/encodings, then provide:

```json
{
  "artifact_digest": "FROM_COMMIT_OR_STATUS",
  "reviewer": "current Claude",
  "method": "current_agent_visual_review",
  "checks": {"data_verified":true,"render_inspected":true,"interactions_tested":true},
  "dimensions": {
    "data_correctness":{"score":0.9,"evidence":"Verified every plotted relative time against Python output."},
    "analytic_clarity":{"score":0.8,"evidence":"Three episodes share a zero line and reveal matching offsets."},
    "readability":{"score":0.8,"evidence":"All labels are readable at the target output size."},
    "visual_hierarchy":{"score":0.8,"evidence":"Posting has the strongest accent; reference grids remain secondary."},
    "annotation_quality":{"score":0.7,"evidence":"Main actions are named, with caveat under the axis."},
    "interaction":{"score":0.8,"evidence":"Click and keyboard selection reveal the correct source row; clear works."}
  },
  "issues":[{"severity":"medium","target":"#annotation-0","message":"Label competes with a nearby mark.","fix":"Move it above the lane and preserve the shared scale."}],
  "verdict":"revise"
}
```

`method` may also be `human_review` or `external_model` only when actually used. If visual inspection is unavailable, do not guess scores: leave the run awaiting review and report that limitation. High-severity errors and failed checks block finalization regardless of scores. Verdicts are `revise`, `blocked`, `ready`. Scores are uncalibrated reviewer judgments; automatic geometry checks do not certify data correctness, clipping or overlaps.

After review, generate a patch plan, write updated design against the current base, render into a new working directory and commit. Feedback JSON is `{"request":"Make posting more prominent, name the actions, and retain all rows."}`. Default budget is three versions including the first; extend only when requested, rather than silently iterating indefinitely.
