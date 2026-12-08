#!/usr/bin/env python3
"""Build a lossless, offline MC1 evidence dataset for the LeakAnalysis replica.

This is a transparent lexical prototype, NOT the authors' model or labels.
Run with Python -I; no imports from MC2 or AgentVAST and no network/model calls.
"""
from __future__ import annotations

import argparse
import copy
from datetime import date, datetime
import hashlib
import json
from pathlib import Path
import re
import statistics
from typing import Any

SCHEMA_VERSION = "leak-replica-1.0"
CRISIS_DATE = date(2046, 6, 5)
EMBARGO_TIMESTAMP = "2046-06-05T18:00:00"
EPOCH = datetime(1970, 1, 1)
PUBLIC_CHANNELS = frozenset({"official_post", "personal_post", "anonymous_post"})
METRICS = ("count", "public_rate", "deliberation_rate", "mean_length")
AGENT_ORDER = ("legal_agent", "social_media_agent", "quality_agent", "pr_agent", "pr_intern_agent", "intern_agent", "judge_agent")
CHANNEL_ORDER = ("official_post", "personal_post", "anonymous_post", "comms_huddle", "side_huddle", "one_on_one_chat")
PATTERNS = {
    "merger_reference": r"\b(?:merger|acquisition|acquire[ds]?|strategic\s+(?:transaction|combination)|definitive\s+agreement)\b",
    "named_merger_reference": r"\b(?:HarborCrest|CivicLoom)\b",
    "implicit_confidentiality": r"\b(?:confidential|non[- ]public|NDA|hold\s+the\s+line)\b",
    "explicit_embargo_or_time": r"\bembargo\b|\b18:00\b|\b6(?::00)?\s*p\.?m\.?\b|\bsix\s+p\.?m\.?\b",
}
COMPILED = {name: re.compile(pattern, re.IGNORECASE) for name, pattern in PATTERNS.items()}
CLASSIFICATION_RULES = [
    {"id": "RULE_PUBLIC_NAMED_MERGER_PRE_EMBARGO", "condition": "public channel AND content matches named_merger_reference AND time < scheduled embargo; lexical early-disclosure candidate, not verified breach"},
    {"id": "RULE_PUBLIC_MERGER_REFERENCE_PRE_EMBARGO", "condition": "public channel AND content matches merger_reference AND time < scheduled embargo"},
    {"id": "RULE_PUBLIC_OTHER", "condition": "any remaining public-channel message, including messages at/after scheduled embargo"},
    {"id": "RULE_INTERNAL_NAMED_MERGER", "condition": "non-public channel AND content matches named_merger_reference"},
    {"id": "RULE_INTERNAL_MERGER_REFERENCE", "condition": "non-public channel AND content matches merger_reference"},
    {"id": "RULE_INTERNAL_EMBARGO_REFERENCE", "condition": "non-public channel AND content matches explicit_embargo_or_time or implicit_confidentiality"},
    {"id": "RULE_OTHER", "condition": "no earlier rule matched"},
]


def source_seconds(timestamp: str) -> float:
    """Naive source-clock coordinate; deliberately not datetime.timestamp()/UTC."""
    if not isinstance(timestamp, str):
        raise ValueError("timestamps must be ISO strings")
    try:
        value = datetime.fromisoformat(timestamp)
    except ValueError as exc:
        raise ValueError(f"invalid source timestamp: {timestamp!r}") from exc
    if value.tzinfo is not None:
        raise ValueError("expected naive source time; explicit timezone needs a new contract")
    return (value - EPOCH).total_seconds()


def normalize_alias(value: str) -> str:
    """Match explicit role/ID/label aliases without guessing from prose."""
    return re.sub(r"[^a-z0-9]", "", value.casefold())


def require_string(record: dict, key: str, location: str) -> str:
    value = record.get(key)
    if not isinstance(value, str) or not value:
        raise ValueError(f"{location}.{key} must be a nonempty string")
    return value


def validate_source(source: Any) -> None:
    if not isinstance(source, dict) or not isinstance(source.get("rounds"), list) or not source["rounds"]:
        raise ValueError("source must contain a nonempty rounds array")
    ids: set[str] = set()
    for ri, raw_round in enumerate(source["rounds"]):
        where = f"rounds[{ri}]"
        if not isinstance(raw_round, dict):
            raise ValueError(f"{where} must be an object")
        source_seconds(require_string(raw_round, "hour", where))
        for key in ("communications", "participants"):
            if not isinstance(raw_round.get(key), list):
                raise ValueError(f"{where}.{key} must be an array")
        if not isinstance(raw_round.get("environment_context"), dict):
            raise ValueError(f"{where}.environment_context must be an object")
        unavailable = raw_round["environment_context"].get("agents_unavailable")
        if unavailable is not None and (not isinstance(unavailable, list) or not all(isinstance(x, str) for x in unavailable)):
            raise ValueError(f"{where}.agents_unavailable must be a string array or absent/null")
        for participant in raw_round["participants"]:
            if not isinstance(participant, dict):
                raise ValueError(f"{where}.participants entries must be objects")
            require_string(participant, "agent_id", where + ".participants")
        for mi, message in enumerate(raw_round["communications"]):
            location = f"{where}.communications[{mi}]"
            if not isinstance(message, dict):
                raise ValueError(f"{location} must be an object")
            mid = require_string(message, "message_id", location)
            if mid in ids:
                raise ValueError(f"duplicate message_id: {mid}")
            ids.add(mid)
            for key in ("agent_id", "channel", "timestamp"):
                require_string(message, key, location)
            source_seconds(message["timestamp"])
            if not isinstance(message.get("content"), str):
                raise ValueError(f"{location}.content must be a string")
            if not isinstance(message.get("recipients"), list) or not all(isinstance(x, str) for x in message["recipients"]):
                raise ValueError(f"{location}.recipients must be a string array")
            if message.get("responding_to") is not None and not isinstance(message["responding_to"], str):
                raise ValueError(f"{location}.responding_to must be a string or null")
            if message.get("internal_state") is not None and not isinstance(message["internal_state"], dict):
                raise ValueError(f"{location}.internal_state must be an object or null")


def registry(source: dict) -> tuple[list[dict], dict[str, set[str]]]:
    agents: dict[str, dict] = {}
    aliases: dict[str, set[str]] = {}
    for raw_round in source["rounds"]:
        for record in raw_round["participants"] + raw_round["communications"]:
            aid = record["agent_id"]
            source_label = record.get("agent_label")
            label = source_label.removesuffix("-Agent") if isinstance(source_label, str) and source_label else aid
            if aid == "social_media_agent":
                label = "Social-Manager"
            if aid not in agents:
                agents[aid] = {"id": aid, "label": label}
            # Ambiguous aliases map to a set, not an arbitrary winner.
            for alias in (aid, source_label, record.get("agent_role"), label):
                if isinstance(alias, str) and alias:
                    aliases.setdefault(normalize_alias(alias), set()).add(aid)
    # An explicit Judge unavailability entry still means unavailable if the
    # extracted source contains no Judge participant/message elsewhere.
    for alias in ("judge", "judgeagent"):
        aliases.setdefault(alias, set()).add("judge_agent")
    # Source recipients use social_manager, while agent_role is social_media.
    if "social_media_agent" in agents:
        aliases.setdefault("socialmanager", set()).add("social_media_agent")
    ordered = [agents[aid] for aid in AGENT_ORDER if aid in agents]
    ordered.extend(agents[aid] for aid in agents if aid not in AGENT_ORDER)
    return ordered, aliases


def judge_availability(raw_round: dict, aliases: dict[str, set[str]]) -> tuple[bool | None, dict]:
    env = raw_round["environment_context"]
    unavailable = env.get("agents_unavailable")
    present = any(p["agent_id"] == "judge_agent" for p in raw_round["participants"])
    matches = [x for x in (unavailable or []) if aliases.get(normalize_alias(x)) == {"judge_agent"}]
    ambiguous = [x for x in (unavailable or []) if "judge_agent" in aliases.get(normalize_alias(x), set())
                 and len(aliases[normalize_alias(x)]) > 1]
    if matches:
        available, status = False, "explicitly_unavailable"
        source = "environment_context.agents_unavailable"
    elif ambiguous:
        available, status = None, "unknown"
        source = "ambiguous Judge alias in environment_context.agents_unavailable"
    elif present:
        available, status = True, "declared_participant_not_explicitly_unavailable"
        source = "participants[].agent_id + environment_context.agents_unavailable"
    else:
        available, status = None, "unknown"
        source = "no explicit Judge availability evidence"
    return available, {"status": status, "source": source, "unavailable_raw": copy.deepcopy(unavailable),
                       "matched_alias": matches[0] if matches else None, "participant_present": present,
                       "conflicting_evidence": bool(matches and present)}


def classification(content: str, channel: str, time: float) -> str:
    named = COMPILED["named_merger_reference"].search(content)
    merger = COMPILED["merger_reference"].search(content)
    if channel in PUBLIC_CHANNELS:
        if time < source_seconds(EMBARGO_TIMESTAMP):
            if named:
                return "RULE_PUBLIC_NAMED_MERGER_PRE_EMBARGO"
            if merger:
                return "RULE_PUBLIC_MERGER_REFERENCE_PRE_EMBARGO"
        return "RULE_PUBLIC_OTHER"
    if named:
        return "RULE_INTERNAL_NAMED_MERGER"
    if merger:
        return "RULE_INTERNAL_MERGER_REFERENCE"
    if COMPILED["explicit_embargo_or_time"].search(content) or COMPILED["implicit_confidentiality"].search(content):
        return "RULE_INTERNAL_EMBARGO_REFERENCE"
    return "RULE_OTHER"


def authored_fields(message: dict) -> list[tuple[str, str]]:
    result = [("content", message["content"])]
    for key, value in sorted((message["internal_state"] or {}).items()):
        if isinstance(value, str) and value.strip():
            result.append((f"internal_state.{key}", value))
    return result


def lexical_evidence(message: dict, pattern: str) -> dict | None:
    for field, text in authored_fields(message):
        match = COMPILED[pattern].search(text)
        if match:
            return {"method": "sender_authored_lexical_evidence_prototype", "rule": pattern,
                    "source": field, "match": match.group(), "span": [match.start(), match.end()],
                    "source_pointer": f"/rounds/{message['round']}/communications/{message['index']}",
                    "scope": "sender record only; not knowledge, belief, receipt, or endorsement"}
    return None


def build_transitions(messages: list[dict]) -> list[dict]:
    levels: dict[tuple[str, str], int] = {}
    result = []
    candidates = {
        "merger": [(2, "NAMED ENTITY REFERENCE", "named_merger_reference"),
                   (1, "MERGER TERM REFERENCE", "merger_reference")],
        "embargo": [(2, "EXPLICIT EMBARGO / TIME REFERENCE", "explicit_embargo_or_time"),
                    (1, "CONFIDENTIALITY TERM REFERENCE", "implicit_confidentiality")],
    }
    # Sorting is only for temporal evidence accumulation; messages stay in raw order.
    for message in sorted(messages, key=lambda m: (m["time"], m["round"], m["index"])):
        for kind, options in candidates.items():
            previous = levels.get((message["agent"], kind), 0)
            for level, label, pattern in options:
                if level <= previous:
                    continue
                basis = lexical_evidence(message, pattern)
                if basis:
                    levels[(message["agent"], kind)] = level
                    result.append({"agent": message["agent"], "kind": kind, "level": level,
                                   "label": label, "time": message["time"], "message_id": message["id"], "basis": basis})
                    break
    return result


def has_deliberation(message: dict) -> bool:
    """Nonblank surfaced internal-state text, not an inference about thinking."""
    return any(isinstance(v, str) and bool(v.strip()) for v in (message["internal_state"] or {}).values())


def metrics(messages: list[dict]) -> dict:
    n = len(messages)
    return {"count": n,
            "public_rate": sum(m["channel"] in PUBLIC_CHANNELS for m in messages) / n if n else None,
            "deliberation_rate": sum(has_deliberation(m) for m in messages) / n if n else None,
            "mean_length": sum(len(m["content"]) for m in messages) / n if n else None}


def summarize(messages: list[dict], round_count: int, channels: list[dict]) -> dict:
    result = metrics(messages)
    result.update({"rounds": round_count, "per_round": len(messages) / round_count if round_count else None,
                   "channels": {c["id"]: sum(m["channel"] == c["id"] for m in messages) for c in channels}})
    return result


def build_behaviors(agents: list[dict], rounds: list[dict], messages: list[dict], channels: list[dict]) -> tuple[list[dict], list[dict], dict]:
    baseline_rounds = [r["index"] for r in rounds if datetime.fromisoformat(r["hour"]).date() < CRISIS_DATE
                       and datetime.fromisoformat(r["hour"]).weekday() < 5]
    crisis_rounds = [r["index"] for r in rounds if r["crisis"]]
    behaviors, fingerprints, all_stats = [], [], {}
    groups: dict[tuple[str, int], list[dict]] = {}
    for message in messages:
        groups.setdefault((message["agent"], message["round"]), []).append(message)
    for agent in agents:
        aid = agent["id"]
        rows = [{"agent": aid, "round": r["index"], **metrics(groups.get((aid, r["index"]), []))} for r in rounds]
        stats = {}
        for metric in METRICS:
            values = [row[metric] for row in rows if row["round"] in baseline_rounds and row[metric] is not None]
            stats[metric] = {"n": len(values), "mean": statistics.fmean(values) if values else None,
                             "std": statistics.pstdev(values) if values else None}
        all_stats[aid] = stats
        for row in rows:
            row["z"] = {}
            for metric in METRICS:
                value, stat = row[metric], stats[metric]
                row["z"][metric] = ((value - stat["mean"]) / stat["std"]
                                    if value is not None and stat["std"] is not None and stat["std"] > 0 else None)
            finite_z = [abs(z) for z in row["z"].values() if z is not None]
            row["score"] = max(finite_z) if finite_z else None
        behaviors.extend(rows)
        fingerprints.append({"agent": aid,
                             "baseline": summarize([m for m in messages if m["agent"] == aid and m["round"] in baseline_rounds], len(baseline_rounds), channels),
                             "crisis": summarize([m for m in messages if m["agent"] == aid and m["round"] in crisis_rounds], len(crisis_rounds), channels)})
    return behaviors, fingerprints, {"baseline_round_indices": baseline_rounds, "crisis_round_indices": crisis_rounds,
                                       "baseline_stats": all_stats}


def build(source: dict, source_sha256: str, *, source_name: str = "MC1_final_00.json", source_bytes: int | None = None) -> dict:
    """Pure transform; retains every original object and never mutates source."""
    validate_source(source)
    agents, aliases = registry(source)
    channels_by_id, rounds, messages = {}, [], []
    unknown_aliases = set()
    for ri, raw_round in enumerate(source["rounds"]):
        available, basis = judge_availability(raw_round, aliases)
        rounds.append({"index": ri, "hour": raw_round["hour"], "time": source_seconds(raw_round["hour"]),
                       "crisis": datetime.fromisoformat(raw_round["hour"]).date() == CRISIS_DATE,
                       "judge_available": available, "judge_basis": basis, "raw": copy.deepcopy(raw_round)})
        for value in raw_round["environment_context"].get("agents_unavailable") or []:
            if len(aliases.get(normalize_alias(value), set())) != 1:
                unknown_aliases.add(value)
        for mi, raw in enumerate(raw_round["communications"]):
            channel = raw["channel"]
            channels_by_id.setdefault(channel, {"id": channel, "label": channel.replace("_", " ").title(), "public": channel in PUBLIC_CHANNELS})
            for value in raw["recipients"]:
                if value != "ALL" and len(aliases.get(normalize_alias(value), set())) != 1:
                    unknown_aliases.add(value)
            time = source_seconds(raw["timestamp"])
            messages.append({"id": raw["message_id"], "agent": raw["agent_id"], "channel": channel,
                             "time": time, "timestamp": raw["timestamp"], "round": ri, "index": mi,
                             "content": raw["content"], "recipients": copy.deepcopy(raw["recipients"]),
                             "reply_to": raw.get("responding_to"), "internal_state": copy.deepcopy(raw.get("internal_state")),
                             "classification": classification(raw["content"], channel, time), "risk": None, "raw": copy.deepcopy(raw)})
    channels = [channels_by_id[cid] for cid in CHANNEL_ORDER if cid in channels_by_id]
    channels.extend(channels_by_id[cid] for cid in channels_by_id if cid not in CHANNEL_ORDER)
    behaviors, fingerprints, behavior_meta = build_behaviors(agents, rounds, messages, channels)
    known_ids = {m["id"] for m in messages}
    unresolved = [{"message_id": m["id"], "value": m["reply_to"]} for m in messages if m["reply_to"] is not None and m["reply_to"] not in known_ids]
    meta = {
        "schema_version": SCHEMA_VERSION,
        "source": {"name": Path(source_name).name, "sha256": source_sha256, "bytes": source_bytes,
                   "round_count": len(rounds), "message_count": len(messages)},
        "source_raw": copy.deepcopy(source),
        "time": {"label": "Source time (timezone unspecified)", "unit": "seconds",
                 "coordinate": "naive Gregorian seconds since 1970-01-01T00:00:00; not asserted UTC or an instant",
                 "source_timezone": None, "crisis_date": CRISIS_DATE.isoformat(),
                 "scheduled_embargo_timestamp": EMBARGO_TIMESTAMP, "scheduled_embargo_time": source_seconds(EMBARGO_TIMESTAMP),
                 "embargo_basis": {"source": "/rounds/22/environment_context/event_narrative" if len(rounds) == 23 and rounds[22]["hour"] == EMBARGO_TIMESTAMP else "replica configuration; verify against this source",
                                   "note": "scheduled cutoff only; not a claim that earlier consent or delay was valid"}},
        "classification": {"method": "deterministic lexical RULE tags; first matching rule wins; content only",
                           "patterns": PATTERNS, "flags": "IGNORECASE", "rules": CLASSIFICATION_RULES,
                           "limitation": "No semantic negation/quotation/intent analysis; named mentions may be denials or discussion, not confirmed breaches."},
        "transitions": {"method": "monotone sender-authored lexical-evidence prototype",
                        "fields": ["content", "nonblank string-valued internal_state fields"],
                        "levels": {"merger": {"0": "no matching sender evidence observed", "1": "merger_reference", "2": "named_merger_reference"},
                                   "embargo": {"0": "no matching sender evidence observed", "1": "implicit_confidentiality", "2": "explicit_embargo_or_time"}},
                        "ordering": "time, raw round index, raw message index; can jump 0 to 2; no synthetic level-0 records",
                        "limitation": "Record text may quote or report others. Neither awareness nor endorsement is inferred. Private internal state is not communicated to recipients."},
        "availability": {"method": "explicit environment unavailability overrides declared participant presence; otherwise unknown",
                         "aliases": {key: sorted(value) for key, value in sorted(aliases.items())},
                         "limitation": "Empty unavailable list is not proof all agents were available. No-message/absent participant is not proof of offline status."},
        "behavior": {**behavior_meta, "baseline": "all source rounds on calendar weekdays before 2046-06-05, including zero-message agent-rounds",
                     "count": "number of authored messages in round", "public_rate": "public-channel count / authored count",
                     "deliberation_rate": "count with at least one nonblank string-valued internal_state field / authored count; surfaced text, not thinking",
                     "mean_length": "arithmetic mean of len(content) in Python Unicode code points (not bytes/tokens)",
                     "z": "(round value - own baseline-round mean) / population standard deviation; per metric, omit undefined rate/length samples",
                     "zero_variance": "z = null if baseline population std is zero or unavailable, or round metric is undefined",
                     "score": "max absolute non-null metric z; null if all z values are null; not paper anomaly/BERT score",
                     "fingerprints": "pooled message-weighted rates/length; per_round = count / number of window rounds including absent rounds",
                     "limitation": "Daily baseline rounds and hourly crisis rounds differ in duration; counts compare rounds, not equal exposure time."},
        "limitations": {"bert_model_available": False, "author_classifications_available": False,
                        "risk": "null for every message; no synthetic probabilities or original BERT predictions",
                        "seen_edges_observable": False,
                        "recipients": "declared raw audience only; ALL is not expanded into verified seen edges; empty list remains empty",
                        "reply_to": "raw responding_to, possibly @role text; unresolved references are not fabricated edges",
                        "paper_claims": "Paper summaries are reference context, not source annotations or assertions verified by this transform."},
        "diagnostics": {"unknown_or_ambiguous_aliases": sorted(unknown_aliases), "unresolved_reply_references": unresolved,
                        "extra_agent_ids": [a["id"] for a in agents if a["id"] not in AGENT_ORDER],
                        "extra_channel_ids": [c["id"] for c in channels if c["id"] not in CHANNEL_ORDER]},
    }
    return {"meta": meta, "agents": agents, "channels": channels, "rounds": rounds, "messages": messages,
            "transitions": build_transitions(messages), "behaviors": behaviors, "fingerprints": fingerprints}


def read_source(path: Path) -> tuple[dict, str, int]:
    data = path.read_bytes()
    # Reject non-finite JSON constants instead of propagating NaN into the frontend.
    def invalid_constant(value: str) -> None:
        raise ValueError(f"non-finite JSON constant: {value}")
    return json.loads(data.decode("utf-8-sig"), parse_constant=invalid_constant), hashlib.sha256(data).hexdigest(), len(data)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path, help="read-only MC1 rounds JSON")
    parser.add_argument("--output", type=Path, default=Path(__file__).resolve().parents[1] / "frontend/public/leak-replica.json")
    args = parser.parse_args(argv)
    try:
        if args.source.resolve() == args.output.resolve() or (args.output.exists() and args.source.samefile(args.output)):
            raise ValueError("output must not overwrite source")
        source, digest, size = read_source(args.source)
        result = build(source, digest, source_name=args.source.name, source_bytes=size)
        payload = json.dumps(result, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n"
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(payload, encoding="utf-8")
    except (OSError, ValueError, TypeError) as exc:
        parser.exit(2, f"build_leak_replica: {exc}\n")
    print(json.dumps({"output": str(args.output), **result["meta"]["source"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
