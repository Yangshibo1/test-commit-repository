# Conversation checkpoints

The current agent shows intermediate artifacts and waits for actual feedback. The tool stores records, not independent proof that a human spoke. Use the same `--project` and `--run` throughout.

## Commands

```bash
python "$CLAUDE_SKILL_DIR/scripts/visualize.py" checkpoint.status --project PROJECT --run RUN
python "$CLAUDE_SKILL_DIR/scripts/visualize.py" checkpoint.present --project PROJECT --run RUN --checkpoint problem --state-version 0 --file PROBLEM.json
# Chat-only mode: end turn, then record the real user reply. Panel mode uses review.wait/receive/resolve:
python "$CLAUDE_SKILL_DIR/scripts/visualize.py" checkpoint.respond --project PROJECT --run RUN --checkpoint problem --state-version 1 --presentation-digest DIGEST_FROM_PRESENT --file REPLY.json
```

Reply format: `{"decision":"accept","user_message":"问题理解正确，继续"}` or `{"decision":"revise","user_message":"改为比较每个Agent，不按片段比较"}`. Keep optional conversation/turn references when available. Never write a hypothetical response as actual user feedback. Both state version and presentation digest must be current.

## Required presentations

| Checkpoint | Required content keys | What to show the user |
|---|---|---|
| problem | question, scope, finding, limitations | What will be investigated, evidence status, data boundaries |
| abstraction | tasks, data_objects, fields, transformations, limitations | Domain-to-abstract-task table and data field/type/role table |
| encoding | candidates, encodings, rationale, interactions | Candidate sketches and explicit data-to-mark mapping, scales, layout and rationale |
| prototype | summary, evaluation, changes | Rendered figure, tested interactions, outstanding issues and version differences |

`fields` is a nonempty array of `{name,type,role}` using actual snapshot fields. Tasks and data objects should explain analytical meaning, not just list column names. `encoding.candidates` and `encoding.encodings` must equal the pending design spec exactly; the presentation also binds its full spec digest. `prototype` binds the current rendered artifact and revision.

Example abstraction:

```json
{
  "tasks": [{"operation":"compare","target":"ordering and timing across episodes","reason":"identify similarities and differences"}],
  "data_objects": ["one event per record", "episodes grouping events"],
  "fields": [{"name":"seconds","type":"quantitative","role":"time offset from posting"},{"name":"topic","type":"nominal","role":"comparison group"}],
  "transformations": ["seconds=event.when-post.when; preserve event IDs"],
  "limitations": ["Temporal similarity is not causality; selected episodes are not a baseline"]
}
```

Problem and abstraction may be presented together to reduce interruptions. They remain separate records; downstream drafts may refer to upstream presented drafts, but acceptance is ordered and tools block design until BOTH are accepted. Use checkpoint.present to publish readable content to the review panel. In chat-only mode, show readable content in Claude. Merely writing an unregistered JSON file is insufficient.

## Change handling

- Registering a new upstream presentation invalidates downstream confirmations; old files and replies remain in the journal.
- A revise response does not authorize progression. Update that presentation and wait again.
- An unchanged confirmation is reusable. Changed encodings must be shown and confirmed against the new digest.
- After commit, present/review the prototype. A new rendered revision needs its own prototype confirmation before finish.
- `design` requires problem+abstraction acceptance; `commit` additionally requires encoding acceptance; `finish` requires current prototype acceptance and the existing data/visual/interaction review gates.
- This demo adds interactive checkpoints. Full cross-run data replacement and automatic diagnosis/reframing remain future work; link a new run when replacing input data.
