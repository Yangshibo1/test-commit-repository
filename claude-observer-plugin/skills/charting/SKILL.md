---
name: charting
description: Create and revise consistent interactive Vega-Lite charts from real datasets using the AgentVAST charting tools. Use for data-to-chart tasks and chart refinement in this project.
---

# Dataset → Chart

Use `python -m agentvast.chart_cli --project PROJECT ACTION` through the normal Bash tool.
`PROJECT` is `AGENTVAST_PROJECT_ROOT` when configured, otherwise the user's analysis project.
The module does not require an active enforced Run; if a Run is active, continue following its existing Plan/Node boundaries and record real outputs.

1. Register the real CSV/JSON file: `dataset.register --file PATH`. Inspect the returned profile, types, missing values and bounded sample. Use `dataset.inspect --dataset ID` to reread it. Never replace the user's data with a demonstration file.
2. State the user question and a short design justification. If the statistical question is ambiguous, clarify material assumptions. Perform actual cleaning/aggregation with analysis code, then register the resulting view. Current limits: flat table, UTF-8 CSV or JSON record array, 8 MB / 20,000 rows; do not silently drop rows to fit.
3. Save a UTF-8 request JSON file with `dataset_id`, `goal`, `design: {task,rationale}`, `spec`, and `interactions`. `spec` is native Vega-Lite with `data: {name: "chart_data"}` and real `mark`/`encoding` fields. Supported marks: bar, line, point, rect. Source data, theme, runtime params and previews are supplied by the module; do not put data.values, data.url, datasets, transforms or config in the source spec.
4. Run `chart.create --payload-file PATH`. Fix returned field/type/aggregation errors; do not invent fields or chart values. The tool actually compiles and renders the chart, and returns artifact paths.
5. Open the returned PNG using the host's image-reading tool, when available. Inspect labels, axes, legend, encoding and whether the chart answers the question. A successful compile does not constitute visual review. Clearly report when no image was inspected. After the first draft, limit automatic repair to two iterations before reporting remaining issues.
6. For refinement, first run `chart.get --chart ID`. Preserve human_overrides. Save `{base_revision, request_id, changes: {spec,goal,interactions}, note}` and call `chart.patch --chart ID --payload-file PATH`. Use a new unique request ID for a new change, reuse it only when retrying the exact same request. On conflict, reread current state rather than overwriting it. Agent commands cannot remove human style overrides.
7. `chart.preview --chart ID` returns current PNG/SVG paths. Publish a chosen version with `chart.publish --chart ID --revision N`. Report the chart ID, revision, file paths, design basis and unresolved warnings; program checks, visual review and user approval are distinct.

Supported interactions: tooltip; select (point selection); zoom (continuous x/y only); legend (discrete color). Select and legend are separately enabled in the first version. Keep long JSON in files and use `--payload-file` to avoid shell quoting mistakes. Data and chart versions remain local and immutable; publication is local to the workbench.
