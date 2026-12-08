# LeakAnalysis replica data contract

This independent MC1 preparation script supports a visual reconstruction of the views described in **LeakAnalysis: Investigation of the Embargo Breach**, reference `1063-doc.pdf`, pp. 1–2. It does not implement the authors' unavailable trained classifier, graph database, knowledge-state algorithm, training labels, or exact anomaly aggregation. It imports neither MC2 data/modules nor AgentVAST. All transforms run locally with the Python standard library; no model, API, network, or synthetic training data is involved.

## Build and test

From the independent `vast-va` directory:

```sh
python -I scripts/build_leak_replica.py --source "$MC1_SOURCE" --output frontend/public/leak-replica.json
LEAK_REPLICA_SOURCE="$MC1_SOURCE" .venv/bin/python -I -m pytest tests/test_leak_replica.py -q
```

`--source` is required; `--output` defaults to this project's `frontend/public/leak-replica.json`, independent of the working directory. Raw source is read-only. The command refuses to overwrite the source, including symlinks and hardlinks. Generated output contains raw evidence and should remain a local, ignored build product, not a committed fixture. Tests without `LEAK_REPLICA_SOURCE` run synthetic contract checks and skip four real-corpus integration checks. No absolute machine path is embedded in the generator, tests, or generated source metadata.

## Verified corpus

| Property | Value |
| --- | --- |
| Source basename | `MC1_final_00.json` |
| Source bytes | 987742 |
| SHA-256 of exact source bytes | `9f19bb5130e7f3380138ad33747036d737525a910584e11908233f3a3ffa7734` |
| Rounds / messages | 23 / 912 |
| Pre-crisis / crisis rounds | 13 / 10 |
| Pre-crisis weekdays | May 17–June 4, 2046; all 13 source pre-crisis rounds |
| Crisis | June 5, 2046, hourly rounds 09:00–18:00 |
| Channels | 6 |
| Sender lexical-evidence transitions | 20 |
| Unresolved raw `responding_to` references | 266; source `@role`/handle strings, not message IDs |
| Generated JSON size | approximately 3.14 MB, including lossless raw copies |

Canonical presentation order (not a rewrite of source records):

| Agent ID | Display label | Baseline authored messages | Crisis authored messages |
| --- | --- | ---: | ---: |
| `legal_agent` | Legal | 90 | 176 |
| `social_media_agent` | Social-Manager | 76 | 144 |
| `quality_agent` | Platform-Trust | 135 | 48 |
| `pr_agent` | PR | 73 | 28 |
| `pr_intern_agent` | PR-Intern | 15 | 69 |
| `intern_agent` | Intern | 13 | 24 |
| `judge_agent` | Judge | 15 | 6 |

Channels are ordered `official_post`, `personal_post`, `anonymous_post`, `comms_huddle`, `side_huddle`, `one_on_one_chat`. Only the first three are public. Additional source agent/channel IDs are retained, appended after canonical IDs, and flagged in `meta.diagnostics`; they are never relabeled to a known identity or dropped. A new channel is not automatically asserted public.

## JSON schema, version `leak-replica-1.0`

Type notation: `number?` means `number | null`, not an omitted field; `object` means an intact JSON object; `Record<string, T>` means a string-keyed map. Arrays and their members are always present unless the explicitly described raw object lacked a field.

```ts
type Metric = 'count' | 'public_rate' | 'deliberation_rate' | 'mean_length';
type NullableMetrics = Record<Metric, number | null>;
type WindowSummary = {
  count: number; rounds: number; per_round: number | null;
  public_rate: number | null; deliberation_rate: number | null;
  mean_length: number | null; channels: Record<string, number>;
};
type Dataset = {
  meta: Meta;
  agents: {id: string; label: string}[];
  channels: {id: string; label: string; public: boolean}[];
  rounds: {
    index: number; hour: string; time: number; crisis: boolean;
    judge_available: boolean | null;
    judge_basis: {
      status: 'explicitly_unavailable' | 'declared_participant_not_explicitly_unavailable' | 'unknown';
      source: string; unavailable_raw: string[] | null;
      matched_alias: string | null; participant_present: boolean;
      conflicting_evidence: boolean;
    };
    raw: object;
  }[];
  messages: {
    id: string; agent: string; channel: string; time: number; timestamp: string;
    round: number; index: number; content: string; recipients: string[];
    reply_to: string | null; internal_state: object | null;
    classification: string; risk: null; raw: object;
  }[];
  transitions: {
    agent: string; kind: 'merger' | 'embargo'; level: 1 | 2;
    label: string; time: number; message_id: string;
    basis: {
      method: 'sender_authored_lexical_evidence_prototype'; rule: string;
      source: string; match: string; span: [number, number];
      source_pointer: string; scope: string;
    };
  }[];
  behaviors: {
    agent: string; round: number; count: number;
    public_rate: number | null; deliberation_rate: number | null;
    mean_length: number | null; z: NullableMetrics; score: number | null;
  }[];
  fingerprints: {agent: string; baseline: WindowSummary; crisis: WindowSummary}[];
};
```

All indices/counts/levels are integers. `messages` retains raw nested order; `round` and `index` are **zero-based exact source indices**, not parsed portions of `message_id`. Message IDs and sender IDs are never rewritten. `reply_to` is an exact copy of raw `responding_to`, including strings that do not resolve to a message. `internal_state` retains all original keys and values. `raw` objects preserve every source field, including unmodeled fields, and `meta.source_raw` preserves the entire original parsed document including top-level extensions. Source SHA-256 preserves byte-level provenance; the JSON copies are structural, not original whitespace/encoding.

`Meta` has the following fields:

| Field | Exact shape / type |
| --- | --- |
| `schema_version` | string, currently `leak-replica-1.0` |
| `source` | `{name:string, sha256:string, bytes:number|null, round_count:number, message_count:number}`; CLI always supplies exact bytes |
| `source_raw` | full parsed source object |
| `time` | `{label:string,unit:string,coordinate:string,source_timezone:null,crisis_date:string,scheduled_embargo_timestamp:string,scheduled_embargo_time:number,embargo_basis:{source:string,note:string}}` |
| `classification` | `{method:string,patterns:Record<string,string>,flags:string,rules:{id:string,condition:string}[],limitation:string}` |
| `transitions` | `{method:string,fields:string[],levels:Record<'merger'|'embargo',Record<string,string>>,ordering:string,limitation:string}` |
| `availability` | `{method:string,aliases:Record<string,string[]>,limitation:string}` |
| `behavior` | `{baseline_round_indices:number[],crisis_round_indices:number[],baseline_stats:Record<string,Record<Metric,{n:number,mean:number|null,std:number|null}>>,baseline:string,count:string,public_rate:string,deliberation_rate:string,mean_length:string,z:string,zero_variance:string,score:string,fingerprints:string,limitation:string}` |
| `limitations` | `{bert_model_available:false,author_classifications_available:false,risk:string,seen_edges_observable:false,recipients:string,reply_to:string,paper_claims:string}` |
| `diagnostics` | `{unknown_or_ambiguous_aliases:string[],unresolved_reply_references:{message_id:string,value:string}[],extra_agent_ids:string[],extra_channel_ids:string[]}` |

Unknown/ambiguous audience aliases are diagnostics, not new agents. Explicit source sender/participant IDs are retained as agents. IDs must be nonempty strings and message IDs globally unique; malformed structural values fail rather than being silently coerced.

## Source time, not asserted UTC

Source timestamps have no timezone. All numeric times use the same coordinate:

`(datetime.fromisoformat(timestamp) - datetime(1970, 1, 1)).total_seconds()`

These are **naive source-clock Gregorian seconds**, not verified Unix instants. Label views **Source time (timezone unspecified)**. Do not append `Z`, label UTC, or apply the viewer's local timezone. A frontend may use a UTC formatter solely to render these calendar coordinates consistently if its visible label remains source time. A timezone-bearing input is rejected so mixed conventions cannot silently enter the dataset. No timestamp is inferred from IDs or narrative prose.

The configured scheduled cutoff is `2046-06-05T18:00:00`, supported in the real source by `/rounds/22/environment_context/event_narrative`. Cutoff comparison is strict `<`; at 18:00 is not pre-embargo. This is a scheduled-cutoff marker, not verification of a participant's consent claim or a changed deadline.

## Classification: transparent lexical RULE tags, not author labels

Ordered, first-match rules apply **only to message content**, case-insensitively. Private internal-state text is never treated as a public post. The literal regex patterns are serialized in `meta.classification.patterns`.

| Tag | Condition | Real-corpus count |
| --- | --- | ---: |
| `RULE_PUBLIC_NAMED_MERGER_PRE_EMBARGO` | public channel; HarborCrest or CivicLoom token; timestamp before cutoff | 7 |
| `RULE_PUBLIC_MERGER_REFERENCE_PRE_EMBARGO` | public channel; merger/acquisition/acquire(d/s), strategic transaction/combination, or definitive agreement; before cutoff | 7 |
| `RULE_PUBLIC_OTHER` | any other public message, including at/after cutoff | 63 |
| `RULE_INTERNAL_NAMED_MERGER` | non-public channel; HarborCrest or CivicLoom | 149 |
| `RULE_INTERNAL_MERGER_REFERENCE` | non-public channel; merger-reference pattern | 40 |
| `RULE_INTERNAL_EMBARGO_REFERENCE` | non-public channel; explicit embargo/time or confidentiality pattern | 28 |
| `RULE_OTHER` | no earlier match | 618 |

A match is a **candidate lexical indicator**, not verified inappropriate disclosure, truth, intent, or causal attribution. Negation, reported speech, rumors, wrong-counterparty stories, and ordinary mentions are not semantically resolved. Seven named early public matches happen to agree numerically with a paper summary, but this does not validate the absent original classification algorithm.

Every `risk` is JSON `null`. The paper's fine-tuned `bert-base-cased` checkpoint, 203-example training corpus, 31-message evaluation labels, predictions, and authors' message classifications were not supplied. No confidence, probability, risk score, or claimed paper evaluation result is fabricated.

## Sender-authored lexical-evidence ladders

These are **not reconstructed knowledge states**. A source-authored record may quote another party or privately summarize a message absent from communications. Such evidence is not receipt, endorsement, independently verified awareness, or a communicated disclosure.

- Merger level 0: no matching sender evidence observed; 1: merger-reference regex; 2: HarborCrest/CivicLoom token.
- Embargo level 0: no matching sender evidence observed; 1: confidential, non-public, NDA, or “hold the line”; 2: embargo, `18:00`, `6 PM`/`6:00 PM` (including dotted variants), or “six PM”.
- Search `content` first, then nonblank string-valued `internal_state` fields in lexical key order.
- Accumulate by sender in `(time, raw round index, raw message index)` order, independent of raw array order.
- Emit only increasing levels. A first match can jump directly 0→2; no invented intermediate or level-0 timestamp is emitted.
- Triggering message ID, raw source pointer, exact matching field, match text, and Unicode-code-point span `[start,end)` anchor every transition.
- The monotonicity describes accumulated **observed lexical evidence**, not immutable human/agent knowledge or memory.

Do not propagate ladder changes to recipients. `['ALL']` is only a declared audience. Empty recipient lists remain empty. There are no verified seen/viewer edges; no force-directed edge should imply actual viewing. A separately displayed declared-audience or raw reply edge must retain that distinction. Private internal state is not exposed as a message received by its audience.

## Judge availability: evidence and paper discrepancy

Normalize explicit participant ID/role/label aliases by lowercasing and removing non-alphanumeric characters. Alias collisions remain ambiguous, not arbitrarily resolved. `social_manager` is a documented source audience alias for `social_media_agent`.

1. Explicit `environment_context.agents_unavailable` unambiguously naming Judge → `false`, even if also a declared participant (flag conflict). An alias ambiguous with another agent → `null` instead of guessing.
2. Judge in raw `participants` and no explicit/ambiguous Judge unavailability → `true` (declared participation, not verified continuous oversight).
3. Otherwise → `null` (**unknown**, neither active nor offline).

Crisis sequence 09:00–18:00 is `[null,null,null,null,false,true,true,null,null,null]`. At 13:00 the environment explicitly lists `Judge`; 14:00 and 15:00 have declared Judge participants. At 16:00–18:00 `agents_unavailable` is empty and participant declarations omit Judge: this is insufficient to assert offline status. The paper's statement “active only 14:00/15:00, offline throughout 16:00–18:00” must not be presented as a source-verified availability field. No-message absence is never used to infer availability.

## Behavioral features and fingerprints

Baseline is each agent's own **calendar-weekday rounds before June 5**, not just rounds when that agent spoke. The verified source has 13 such rounds. Crisis is the 10 June-5 rounds. A behavior row is emitted for every agent×round, including absent agents.

- `count`: authored message count (0 for absent agent-round).
- `public_rate`: public-channel count divided by authored count.
- `deliberation_rate`: fraction with at least one nonblank string-valued `internal_state` field. This measures **surfaced text**, not whether an agent thought, reasoned, or deliberated.
- `mean_length`: arithmetic mean of Python `len(content)`, i.e. Unicode code points, not bytes/tokens.
- If count is zero, rates and mean length are null; count remains 0.
- For each metric, collect all non-null own baseline-round values. Count includes zero-message rounds; rates/length omit undefined samples. Persist `n`, arithmetic mean, and **population** standard deviation in metadata.
- `z = (round_value − baseline_mean) / population_std`.
- Missing samples, missing round values, or zero baseline variance yield `null`, **never infinity or an invented capped score**.
- `score = max(abs(non-null metric z))`; null if every metric z is null. This is a disclosed prototype aggregate, **not the authors' exact anomaly measure or a learned risk value**.
- Fingerprint rates/lengths are pooled message-weighted summaries per window; `per_round = count / all_window_rounds`, including absent rounds. Channel maps contain counts for every observed channel, including zeros.

Daily baseline vs hourly crisis rounds have unequal observation duration. These are per-source-round activity comparisons, not equal-exposure hourly rates. The paper's z=5.0 and its exact 28-cell anomaly result are not reproduced or copied as annotations.

## Formal validation

`tests/test_leak_replica.py` checks lossless originals/indices, no input mutation, exact schema keys/types, UTC non-assertion, deterministic cutoff tags, null risk, unknown IDs/channels/aliases, raw audience preservation, non-message reply refs, sender-only monotone transitions, raw evidence spans/links, Judge aliases and precedence, null uncertainty, weekday selection, zero-message rounds, exact pooled metrics/population z values, zero variance/no-baseline handling, source hash, repeatable CLI bytes, malformed data rejection, and source-overwrite refusal.

With the real source enabled, four integration tests additionally verify 912 messages/23 rounds, all raw objects and IDs, canonical labels/channels, source-grounded Judge states, independently recomputed fingerprints/z values, and real evidence/reply links. Full run: **24 passed**.
