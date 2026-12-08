# Review panel and dedicated SDK pipeline

Claude Code holds the working conversation. AgentVAST is a separate review surface for intermediate designs, version history and user feedback. Do not start a second chat or ask the user to copy prompts. No background model calls or terminal injection are involved.

Use the same project/run throughout. After `checkpoint.present`, the panel at `http://127.0.0.1:3000/?page=studio&run=RUN` refreshes automatically. Problem and abstraction share the first review node, encoding is the second, and prototype/evaluation is the third. Publish the actual reasoning artifacts, not internal chain-of-thought. Input snapshots and rendered versions remain immutable.

## Current default: a persistent SDK design session

Use `pipeline.start --project PROJECT --run RUN` after an evidence-backed analysis handoff and `init --interactive`. The web backend owns one ClaudeSDKClient per visual task, carries published decisions and user feedback in application state, and resumes the same session ID after restart. Web edits, questions and confirmations directly enqueue the next interaction; no model polling or session fork is required. Publishing is through the SDK's typed publish_result tool, which validates the stage/version and writes the processing summary. The main Claude terminal remains available for the larger analysis task. See the review URL returned by pipeline.start.

The sections below describe legacy branch/manual-pull tools and apply only when that mode is explicitly supplied.

## Legacy automatic branch execution

Submitting web feedback schedules a one-shot branch of the active Claude terminal session. Native `--resume PARENT --fork-session --session-id CHILD` inherits submitted conversation context without writing into the parent. Unsubmitted terminal text is not part of that context. Session branches share project files; immutable versions, explicit bases, serial branch execution and version checks protect design updates. This is a conversation branch, not a Git branch or worktree.

When the prompt specifies `branch_once`, process only the supplied run/feedback ID. Use review.receive, checkpoint.status, actual creation tools and review.resolve. Do not review.wait or ask for another user turn before acting on the supplied opinion. For revisions publish a new presentation and return the actual processing summary; for questions answer without confirming; for acceptance apply its exact confirmation and prepare the next unconfirmed node. Stop after publishing results, keeping new design approval pending. If blocked, explain the issue and preserve unfinished feedback. Process exit alone is not completion.

The branch uses the existing Claude launcher/provider and allowed editing/execution tools. Permission, authentication, parent-session and model failures are displayed. No automatic retries after ambiguous failure or restart; the user requests retry. The original terminal remains available.

## Manual pull mode: wait and receive

```bash
python "$CLAUDE_SKILL_DIR/scripts/visualize.py" review.wait --project PROJECT --run RUN --timeout 45
python "$CLAUDE_SKILL_DIR/scripts/visualize.py" review.receive --project PROJECT --run RUN --feedback-id ID
```

`review.wait` waits up to 45 seconds and returns pending or previously received, unfinished feedback. An idle result means keep waiting while the user is reviewing; it never authorizes progression. Respect cancellation or a change of task in Claude. No permanent unattended worker is launched. Start a new wait after each idle result, rather than ending the Claude turn while promising automatic continuation. If tools cannot wait, explain that the run must be resumed in Claude; do not claim it is listening.

`review.receive` marks the feedback as received. It returns the exact user's words, kind (`comment`, `revise`, `accept`), checkpoint digest, and the full fixed context packet. The UI changes from 待接收 to 已接收. Process records in creation order. A `needs_rebase` result refers to an old design: do not silently apply it to the new version or infer consent. Its original text is retained and the user can resubmit it against the latest design.

## Act and resolve

- **comment:** discuss the question in Claude; store the short answer as the processing summary in the panel. It changes no confirmation.
- **revise:** edit the requested abstraction/design/chart and publish a new presentation of that checkpoint. Resolve only after that new version is visible. Explain what was changed and any part not addressed; the tool checks publication, not semantic correctness. New upstream presentations invalidate downstream confirmations. If a request is ambiguous or cannot be met, explain the issue without resolving it as completed; ask in Claude and keep the record visible.
- **accept:** `review.resolve` applies the actual submitted confirmation to its exact version(s) in dependency order. Read `checkpoint.status` afterwards, then proceed to the next step. Do not fabricate or duplicate checkpoint.respond records. If a concurrent revision arrived, resolve it before accepting; the tool blocks acceptance while revision feedback remains pending/received.

Write the result file:

```json
{"summary":"Brief user-facing explanation of the actual response or changes."}
```

```bash
python "$CLAUDE_SKILL_DIR/scripts/visualize.py" review.resolve --project PROJECT --run RUN --feedback-id ID --file RESULT.json
```

Only this tool changes the record to 已处理. Exact retries are idempotent; changing a processed summary is rejected. A revision request cannot be resolved without a new presentation. Feedback does not automatically become processed because an unrelated file appeared. Keep checkpoint confirmations distinct from the agent's assessment.

For clear enduring requirements, preserve the original feedback ID and quote when building later designs. Use `review.status` for all records and current/historical presentations; do not silently discard earlier constraints when the context grows. The inbox and structured current artifacts supplement the continuous Claude context.

## Resume and finish

On restart, `review.wait` includes received-but-unfinished feedback. Re-read current state and immutable source version before acting. After a new design is published, wait for its own confirmation. Completing the final review does not bypass the existing figure evaluation and finish gates. If no live feedback has been processed, say only that the interface/tool integration is ready; do not present a preset demo as a real agent collaboration test.
