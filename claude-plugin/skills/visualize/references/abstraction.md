# Task and data abstraction before visual design

Start from the user's actual analysis question, finding and data. Save the task/data abstraction as
a separate JSON object. In the default terminal workflow, start with `init --require-abstraction`,
then run `abstraction --run RUN --file ABSTRACTION.json`. Inspect its readiness before selecting a chart.
`generate` accepts the same object in its `abstraction` field, or reads the one already saved for `--run`.

## Task: what the reader needs to learn

- `purpose`: `present` (known finding), `discover` (open investigation), or `produce` (e.g. annotate evidence).
- `goal`: the domain question and the knowledge or result the figure should support.
- `operations`: order the primary task and any supporting tasks by dependency. For each give a stable `id`,
  `action`, `target_kind`, concrete `target`, domain-independent `description`, `inputs` (data requirement IDs),
  expected `output`, `success_criterion` (a question the reader should answer), and `depends_on` (earlier
  operation IDs, or []). `compare` also requires `comparison_basis` with the comparison scope and common basis.
- `primary_task`: one operation ID that the selected design must serve.
- Actions: `identify`, `compare`, `summarize`, `lookup`, `locate`, `browse`, `explore`, `trace`, `derive`,
  `annotate`, `record`. Targets: `value`, `extreme`, `trend`, `distribution`, `outlier`, `pattern`,
  `association`, `similarity`, `topology`, `path`, `spatial_shape`.

Describe the analytical action and its object before choosing marks, layouts, or interactions. For
example, "Compare the order and timing of event types among episodes aligned to their posting event"
preserves a common reference, while "Analyze temporal data" gives the designer little direction.

## Data: what the task actually needs

- `structures`: one or more of `table`, `network`, `tree`, `field`, `geometry`, `set`, `sequence`.
  Describe analytical structure even if the prepared input is stored in flat CSV/JSON.
- `grain`: what one row represents. `key_fields` must uniquely identify a row at that grain and have no missing values.
  Use `__row_id` only as a snapshot row identifier where the source has no suitable key.
- `attributes`: declare the fields needed for analysis or encoding. Each has `field`, `type` (`nominal`, `ordinal`,
  `quantitative`), `role` (`identifier`, `group`, `measure`, `order`, `source`, `target`, `context`) and `meaning`.
  Quantitative fields require a `unit`. Optional `semantic` of `temporal` or `spatial` requires a `unit` and
  `reference` (e.g. the anchor event, calendar/time zone or coordinate reference).
- `requirements`: for each data object the task depends on, specify `id`, `kind` (`entity`, `attribute`,
  `relationship`, `derived`, `baseline`, `position`, `grid`), `meaning`, `fields` and a concrete `basis`
  describing available evidence or what is missing. Status is `available`, `derived` (already present in the
  input, with a `derivation`), or `missing` (empty or partially available `fields` allowed).
  Relationships require `relation_type`: `grouping`, `ordering`, `pairing`, `hierarchy`, `explicit_link` or
  `inferred_link`. A ready link must bind declared source and target fields. Inferred links require a
  documented derivation and retain that status. A path or topology task requires links or a hierarchy.
- `constraints`: missing or uncertain data, comparisons the source supports, and limits on interpretation.

Example for comparing file-reference events:

```json
{
  "task": {
    "purpose": "present",
    "goal": "Determine whether the local sequence around posting repeats across selected file topics.",
    "primary_task": "compare-sequence",
    "operations": [{
      "id": "compare-sequence",
      "action": "compare",
      "target_kind": "pattern",
      "target": "Order and spacing of recorded actions around each posting event",
      "description": "Compare event sequences at equal offsets from their respective anchors.",
      "comparison_basis": "Same three-second window on either side of each topic's posting event.",
      "inputs": ["events"],
      "output": "Shared and differing action–offset pairs",
      "success_criterion": "Can the reader identify which actions repeat at the same offsets?",
      "depends_on": []
    }]
  },
  "data": {
    "structures": ["table", "sequence"],
    "grain": "One recorded file-reference event for one selected topic.",
    "key_fields": ["topic", "event_id"],
    "attributes": [
      {"field": "topic", "type": "nominal", "role": "group", "meaning": "Selected file topic"},
      {"field": "event_id", "type": "nominal", "role": "identifier", "meaning": "Source event key"},
      {"field": "action", "type": "nominal", "role": "context", "meaning": "Recorded operation"},
      {"field": "seconds", "type": "quantitative", "role": "order", "semantic": "temporal",
       "meaning": "Time relative to posting", "unit": "seconds", "reference": "Posting in the same topic"}
    ],
    "requirements": [
      {"id": "events", "kind": "entity", "status": "available", "meaning": "Topic, action and aligned time of each event",
       "fields": ["topic", "event_id", "action", "seconds"], "basis": "Prepared exact-reference event view"}
    ],
    "constraints": ["A shared file reference and nearby timestamps do not establish a causal path."]
  }
}
```

When the primary task is blocked, prepare evidence-backed data in a new snapshot, or narrow the question
explicitly. Preserve unmet supporting tasks as blocked. For each design candidate include `supports_tasks`
with ready operation IDs and explain how the visual encoding makes those operations possible. The selected
candidate must support the primary task, and encodings may refer to declared attributes only.

Inspect quantitative types, keys, dependencies and task/data alignment before rendering. The program
checks structure and availability. The agent or reviewer must still judge whether the supplied evidence
supports the claim and whether the visual result answers the success criterion.
