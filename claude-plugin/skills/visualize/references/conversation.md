# One conversation, versioned context

For messages received from the design conversation, use the supplied project/run/message IDs. Read:

```bash
python "$CLAUDE_SKILL_DIR/scripts/visualize.py" conversation.context --project PROJECT --run RUN --message-id MESSAGE
python "$CLAUDE_SKILL_DIR/scripts/visualize.py" checkpoint.status --project PROJECT --run RUN
```

The fixed packet describes what the user saw WHEN sending. Current checkpoint status may have changed; use it before writing. A packet includes:

- user goal, evidence status and original limitations;
- the selected presentation, version, digest and candidate list, if relevant;
- currently valid accepted designs, separated from drafts;
- exact enduring user requirements selected by the agent, with original message references;
- six recent dialogue messages, unresolved versus historical revision requests;
- data digest and paths to the profile, design documents and evidence sources;
- the latest user's unmodified message and explicit action, if any.

Do not infer acceptance from a keyword such as “可以”. The message may be a question or a qualified change request. A confirm action can explicitly cover problem+abstraction together; check each current presentation before recording acceptance in dependency order. Confirmations already applied in local demo mode are reusable, not new approvals to fabricate.

For an enduring requirement, write a JSON file:

```json
{"message_id":"SOURCE_USER_MESSAGE_UUID","quote":"exact substring of the user's message","interpretation":"optional interpretation","supersedes":[]}
```

Call `conversation.remember --file FILE --project PROJECT --run RUN`. Every quote is checked against an actual user message. Superseded notes remain in history; a quoted requirement is not independent proof of a data claim. To correct an interpretation, preserve the quote and record the user's correction in a new note.

Always provide the actual user-facing answer via a file containing `{"content":"..."}`:

```bash
python "$CLAUDE_SKILL_DIR/scripts/visualize.py" conversation.reply --project PROJECT --run RUN --message-id MESSAGE --file REPLY.json
```

Replies are correlated to the message and cannot be silently overwritten. New discussion requires a new user message. A short answer may explain a field without changing any design. A change request should update the relevant artifact and state what changed and what remains; do not imply rendering or validation that was not performed.

The web conversation displays structured artifact records and reply-tool output. It does not parse ANSI terminal output. If permission prompts or runtime failures block progress, report this limitation and preserve task state. Runtime details are secondary diagnostics; ordinary conversation should not depend on the user moving between forms or manually relaying prompts.
