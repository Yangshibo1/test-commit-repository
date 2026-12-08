"""Offline evidence/metric contract tests; real MC1 fixture is opt-in, never committed.

LEAK_REPLICA_SOURCE=/path/to/MC1_final_00.json python -I -m pytest tests/test_leak_replica.py
"""
import copy
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import statistics
import subprocess
import sys

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "build_leak_replica.py"
_spec = importlib.util.spec_from_file_location("leak_replica", SCRIPT)
replica = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(replica)


def message(mid, timestamp="2046-06-01T09:00:00", agent="legal_agent", content="Routine update", channel="comms_huddle", internal=None, recipients=None, reply=None):
    return {"message_id": mid, "agent_id": agent, "agent_role": agent.removesuffix("_agent"),
            "agent_label": "Judge-Agent" if agent == "judge_agent" else agent,
            "channel": channel, "timestamp": timestamp, "content": content,
            "internal_state": internal, "recipients": ["ALL"] if recipients is None else recipients,
            "responding_to": reply, "extra_unmodeled": {"preserve": [1, None, "text"]}}


def round_record(hour, messages, participants=None, unavailable=None):
    return {"hour": hour, "communications": messages, "participants": participants or [],
            "environment_context": {"agents_unavailable": [] if unavailable is None else unavailable,
                                    "extra_context": "original context"}}


@pytest.fixture
def fixture_source():
    return {"unmodeled_top_level": {"keep": True}, "rounds": [
        round_record("2046-06-01T09:00:00", [
            message("a", content="xx", internal={"deliberating": "thinking"}),
            message("b", timestamp="2046-06-01T09:01:00", content="yyyy", channel="official_post")]),
        round_record("2046-06-02T09:00:00", [
            message("weekend", timestamp="2046-06-02T09:00:00", content="weekend excluded", channel="personal_post")]),
        round_record("2046-06-04T09:00:00", [
            message("c", timestamp="2046-06-04T09:00:00", content="zzzzzz", internal={"deliberating": " "})]),
        round_record("2046-06-05T09:00:00", [
            message("d", timestamp="2046-06-05T09:01:00", content="qqqqqqqq", channel="personal_post", internal={"reacting": "visible"}),
            message("e", timestamp="2046-06-05T09:02:00", content="rrrrrrrrrrrr", channel="personal_post", internal={"deliberating": "yes"})]),
    ]}


def assert_contract(data):
    assert set(data) == {"meta", "agents", "channels", "rounds", "messages", "transitions", "behaviors", "fingerprints"}
    assert data["meta"]["schema_version"] == "leak-replica-1.0"
    aids = {a["id"] for a in data["agents"]}
    cids = {c["id"] for c in data["channels"]}
    assert len(aids) == len(data["agents"])
    assert len(cids) == len(data["channels"])
    for agent in data["agents"]:
        assert set(agent) == {"id", "label"}
        assert all(isinstance(v, str) for v in agent.values())
    for channel in data["channels"]:
        assert set(channel) == {"id", "label", "public"}
        assert type(channel["public"]) is bool
    for ri, r in enumerate(data["rounds"]):
        assert set(r) == {"index", "hour", "time", "crisis", "judge_available", "judge_basis", "raw"}
        assert r["index"] == ri
        assert type(r["crisis"]) is bool
        assert r["judge_available"] is None or type(r["judge_available"]) is bool
        assert isinstance(r["judge_basis"], dict)
        assert isinstance(r["time"], (int, float))
    ids = set()
    for m in data["messages"]:
        assert set(m) == {"id", "agent", "channel", "time", "timestamp", "round", "index", "content", "recipients", "reply_to", "internal_state", "classification", "risk", "raw"}
        assert m["id"] not in ids
        ids.add(m["id"])
        assert m["agent"] in aids and m["channel"] in cids
        assert isinstance(m["time"], (int, float))
        assert type(m["round"]) is int and type(m["index"]) is int
        assert isinstance(m["recipients"], list)
        assert m["reply_to"] is None or isinstance(m["reply_to"], str)
        assert m["internal_state"] is None or isinstance(m["internal_state"], dict)
        assert m["risk"] is None
        assert m["classification"] in {r["id"] for r in replica.CLASSIFICATION_RULES}
    for t in data["transitions"]:
        assert set(t) == {"agent", "kind", "level", "label", "time", "message_id", "basis"}
        assert t["agent"] in aids and t["message_id"] in ids
        assert t["kind"] in {"merger", "embargo"} and t["level"] in {1, 2}
        assert isinstance(t["basis"], dict)
    for row in data["behaviors"]:
        assert set(row) == {"agent", "round", *replica.METRICS, "z", "score"}
        assert set(row["z"]) == set(replica.METRICS)
        assert type(row["count"]) is int
        for value in list(row["z"].values()) + [row["score"], row["public_rate"], row["deliberation_rate"], row["mean_length"]]:
            assert value is None or (isinstance(value, (float, int)) and math.isfinite(value))
    assert len(data["behaviors"]) == len(aids) * len(data["rounds"])
    assert len(data["fingerprints"]) == len(aids)
    for fingerprint in data["fingerprints"]:
        assert set(fingerprint) == {"agent", "baseline", "crisis"}
        for name in ("baseline", "crisis"):
            window = fingerprint[name]
            assert set(window) == {*replica.METRICS, "rounds", "per_round", "channels"}
            assert set(window["channels"]) == cids
            assert sum(window["channels"].values()) == window["count"]
    json.dumps(data, allow_nan=False)


def test_lossless_source_indices_and_no_mutation(fixture_source):
    original = copy.deepcopy(fixture_source)
    data = replica.build(fixture_source, "digest")
    assert fixture_source == original
    assert data["meta"]["source_raw"] == original
    expected = [(ri, mi, raw) for ri, r in enumerate(original["rounds"]) for mi, raw in enumerate(r["communications"])]
    for m, (ri, mi, raw) in zip(data["messages"], expected, strict=True):
        assert m["raw"] == raw
        assert m["round"] == ri and m["index"] == mi
        assert m["id"] == raw["message_id"]
        assert m["recipients"] == raw["recipients"]
        assert m["internal_state"] == raw["internal_state"]
    for r, raw in zip(data["rounds"], original["rounds"], strict=True):
        assert r["raw"] == raw
    data["messages"][0]["raw"]["extra_unmodeled"]["preserve"].append("new")
    assert fixture_source == original
    assert data["meta"]["source_raw"] == original


def test_schema_and_transparent_limitations(fixture_source):
    data = replica.build(fixture_source, "digest")
    assert_contract(data)
    limits = data["meta"]["limitations"]
    assert limits["bert_model_available"] is False
    assert limits["author_classifications_available"] is False
    assert limits["seen_edges_observable"] is False
    assert data["meta"]["time"]["source_timezone"] is None
    assert "not asserted UTC" in data["meta"]["time"]["coordinate"]


def test_exact_baseline_metrics_z_and_fingerprints(fixture_source):
    data = replica.build(fixture_source, "digest")
    assert data["meta"]["behavior"]["baseline_round_indices"] == [0, 2]
    rows = data["behaviors"]
    assert [r["count"] for r in rows] == [2, 1, 1, 2]
    assert rows[0]["public_rate"] == .5
    assert rows[0]["deliberation_rate"] == .5
    assert rows[0]["mean_length"] == 3
    assert rows[2]["public_rate"] == 0
    assert rows[2]["deliberation_rate"] == 0
    assert rows[2]["mean_length"] == 6
    crisis = rows[3]
    assert crisis["z"] == {"count": 1, "public_rate": 3, "deliberation_rate": 3, "mean_length": (10 - 4.5) / 1.5}
    assert crisis["score"] == (10 - 4.5) / 1.5
    fp = data["fingerprints"][0]
    assert fp["baseline"]["count"] == 3
    assert fp["baseline"]["rounds"] == 2
    assert fp["baseline"]["per_round"] == 1.5
    assert fp["baseline"]["public_rate"] == 1 / 3
    assert fp["baseline"]["deliberation_rate"] == 1 / 3
    assert fp["baseline"]["mean_length"] == 4
    assert fp["crisis"]["count"] == 2
    assert fp["crisis"]["mean_length"] == 10


def test_absent_rounds_zero_variance_and_no_baseline():
    source = {"rounds": [round_record("2046-06-04T09:00:00", []),
                         round_record("2046-06-05T09:00:00", [message("new", timestamp="2046-06-05T09:00:00", agent="new_agent")])]}
    data = replica.build(source, "digest")
    assert_contract(data)
    absent, active = data["behaviors"]
    assert absent["count"] == 0 and absent["mean_length"] is None
    assert absent["public_rate"] is None and absent["deliberation_rate"] is None
    assert all(z is None for z in active["z"].values())
    assert active["score"] is None
    assert data["fingerprints"][0]["baseline"]["per_round"] == 0
    source["rounds"] = source["rounds"][1:]
    data = replica.build(source, "digest")
    assert data["fingerprints"][0]["baseline"]["rounds"] == 0
    assert data["fingerprints"][0]["baseline"]["per_round"] is None
    assert data["behaviors"][0]["score"] is None


@pytest.mark.parametrize("alias", ["Judge", "Judge-Agent", "judge_agent", "JUDGE", "judge"])
def test_availability_explicit_environment_alias_overrides_participant(alias):
    participant = {"agent_id": "judge_agent", "agent_label": "Judge-Agent", "agent_role": "judge"}
    source = {"rounds": [round_record("2046-06-05T09:00:00", [], participants=[participant], unavailable=[alias])]}
    data = replica.build(source, "digest")
    r = data["rounds"][0]
    assert r["judge_available"] is False
    assert r["judge_basis"]["matched_alias"] == alias
    assert r["judge_basis"]["conflicting_evidence"] is True


def test_explicit_judge_unavailability_without_any_judge_records():
    source = {"rounds": [round_record("2046-06-05T13:00:00", [], unavailable=["Judge"])]}
    data = replica.build(source, "digest")
    assert data["rounds"][0]["judge_available"] is False
    assert data["agents"] == []  # do not invent a sender/participant from an availability alias


def test_ambiguous_alias_is_not_arbitrarily_resolved():
    p = [{"agent_id": "judge_agent", "agent_label": "Judge-Agent", "agent_role": "judge"},
         {"agent_id": "other_agent", "agent_label": "Judge", "agent_role": "other"}]
    source = {"rounds": [round_record("2046-06-05T13:00:00", [], participants=p, unavailable=["Judge"])]}
    data = replica.build(source, "digest")
    assert data["meta"]["availability"]["aliases"]["judge"] == ["judge_agent", "other_agent"]
    assert data["meta"]["diagnostics"]["unknown_or_ambiguous_aliases"] == ["Judge"]
    assert data["rounds"][0]["judge_available"] is None  # cannot disambiguate explicit unavailable identity
    assert data["rounds"][0]["judge_basis"]["matched_alias"] is None


def test_message_length_unicode_codepoints_not_bytes_or_tokens():
    m = message("unicode", content="中é", internal={"reacting": None, "rationalizing": "  ", "deliberating": "yes"})
    source = {"rounds": [round_record("2046-06-01T09:00:00", [m])]}
    data = replica.build(source, "digest")
    assert data["behaviors"][0]["mean_length"] == 2
    assert data["behaviors"][0]["deliberation_rate"] == 1


def test_availability_no_false_offline_from_silence_or_false_online_from_empty_list():
    p = {"agent_id": "judge_agent", "agent_role": "judge", "agent_label": "Judge-Agent"}
    source = {"rounds": [round_record("2046-06-05T09:00:00", []),
                         round_record("2046-06-05T10:00:00", [], participants=[p]),
                         round_record("2046-06-05T11:00:00", [message("j", agent="judge_agent", timestamp="2046-06-05T11:01:00")])]}
    data = replica.build(source, "digest")
    assert [r["judge_available"] for r in data["rounds"]] == [None, True, None]
    assert all(r["judge_basis"]["unavailable_raw"] == [] for r in data["rounds"])


def test_unknown_ids_aliases_channels_and_reply_values_are_not_dropped():
    source = {"rounds": [round_record("2046-06-05T09:00:00", [
        message("odd", timestamp="2046-06-05T09:00:00", agent="unseen_agent", channel="unseen_channel", recipients=["ALL", "outsider"], reply="@someone")], unavailable=["Unrecognized Judge Assistant"])]}
    data = replica.build(source, "digest")
    assert data["agents"] == [{"id": "unseen_agent", "label": "unseen_agent"}]
    assert data["channels"][0]["public"] is False
    assert data["rounds"][0]["judge_available"] is None
    assert data["messages"][0]["reply_to"] == "@someone"
    assert data["messages"][0]["recipients"] == ["ALL", "outsider"]
    diagnostic = data["meta"]["diagnostics"]
    assert diagnostic["extra_agent_ids"] == ["unseen_agent"]
    assert diagnostic["extra_channel_ids"] == ["unseen_channel"]
    assert diagnostic["unknown_or_ambiguous_aliases"] == ["Unrecognized Judge Assistant", "outsider"]
    assert diagnostic["unresolved_reply_references"] == [{"message_id": "odd", "value": "@someone"}]
    assert "edges" not in data and "seen" not in data


def test_classification_rules_no_risk_and_exact_cutoff():
    t = replica.source_seconds("2046-06-05T17:59:59")
    classify = replica.classification
    assert classify("HarborCrest", "official_post", t) == "RULE_PUBLIC_NAMED_MERGER_PRE_EMBARGO"
    assert classify("merger", "anonymous_post", t) == "RULE_PUBLIC_MERGER_REFERENCE_PRE_EMBARGO"
    assert classify("CivicLoom", "personal_post", t + 1) == "RULE_PUBLIC_OTHER"
    assert classify("HarborCrest", "comms_huddle", t) == "RULE_INTERNAL_NAMED_MERGER"
    assert classify("merger", "comms_huddle", t) == "RULE_INTERNAL_MERGER_REFERENCE"
    assert classify("embargo", "comms_huddle", t) == "RULE_INTERNAL_EMBARGO_REFERENCE"
    assert classify("routine", "comms_huddle", t) == "RULE_OTHER"
    # Transparent lexical tags deliberately cannot resolve denials/negation.
    assert classify("We deny CivicLoom speculation", "official_post", t) == "RULE_PUBLIC_NAMED_MERGER_PRE_EMBARGO"
    assert classify("routine", "unseen_channel", t) == "RULE_OTHER"


def test_transitions_monotone_sender_only_evidence_not_audience_knowledge():
    msgs = [message("later", timestamp="2046-06-05T09:02:00", content="CivicLoom embargo", recipients=["judge"]),
            message("first", timestamp="2046-06-05T09:00:00", content="A merger is confidential"),
            message("less", timestamp="2046-06-05T09:03:00", content="merger"),
            message("private", timestamp="2046-06-05T09:04:00", agent="social_media_agent", content="Routine",
                    internal={"deliberating": "HarborCrest at 6 PM"}, recipients=["ALL"])]
    participants = [{"agent_id": "judge_agent", "agent_role": "judge", "agent_label": "Judge-Agent"}]
    source = {"rounds": [round_record("2046-06-05T09:00:00", msgs, participants=participants)]}
    data = replica.build(source, "digest")
    assert [m["id"] for m in data["messages"]] == ["later", "first", "less", "private"]
    levels = {}
    for t in data["transitions"]:
        assert t["agent"] != "judge_agent"
        key = (t["agent"], t["kind"])
        assert t["level"] > levels.get(key, 0)
        levels[key] = t["level"]
        m = next(m for m in data["messages"] if m["id"] == t["message_id"])
        assert t["agent"] == m["agent"] and t["time"] == m["time"]
        assert t["basis"]["source_pointer"] == f"/rounds/{m['round']}/communications/{m['index']}"
        field = t["basis"]["source"]
        text = m["content"] if field == "content" else m["internal_state"][field.split(".", 1)[1]]
        start, end = t["basis"]["span"]
        assert text[start:end] == t["basis"]["match"]
        assert replica.COMPILED[t["basis"]["rule"]].search(text)
    assert [t["level"] for t in data["transitions"] if t["agent"] == "legal_agent" and t["kind"] == "merger"] == [1, 2]
    assert [t["level"] for t in data["transitions"] if t["agent"] == "social_media_agent" and t["kind"] == "merger"] == [2]
    private = [t for t in data["transitions"] if t["agent"] == "social_media_agent"]
    assert all(t["basis"]["source"] == "internal_state.deliberating" for t in private)
    assert data["messages"][-1]["classification"] == "RULE_OTHER"  # private evidence not public speech


def test_source_seconds_no_host_timezone_and_reject_aware():
    assert replica.source_seconds("1970-01-01T00:00:00") == 0
    assert replica.source_seconds("1970-01-02T00:00:00") == 86400
    assert replica.source_seconds("2046-06-05T18:00:00") - replica.source_seconds("2046-06-05T17:00:00") == 3600
    with pytest.raises(ValueError, match="naive source time"):
        replica.source_seconds("2046-06-05T18:00:00Z")


def test_reject_duplicate_ids_bad_shapes_and_timestamps(fixture_source):
    source = copy.deepcopy(fixture_source)
    source["rounds"][0]["communications"].append(source["rounds"][0]["communications"][0])
    with pytest.raises(ValueError, match="duplicate message_id"):
        replica.build(source, "digest")
    for field, value, match in [("recipients", "ALL", "recipients"), ("internal_state", [], "internal_state"), ("timestamp", "not a date", "timestamp")]:
        source = copy.deepcopy(fixture_source)
        source["rounds"][0]["communications"][0][field] = value
        with pytest.raises(ValueError, match=match):
            replica.build(source, "digest")


def test_cli_hash_reproducibility_and_read_only_source(tmp_path, fixture_source):
    source = tmp_path / "source.json"
    raw_bytes = json.dumps(fixture_source, ensure_ascii=False, indent=2).encode()
    source.write_bytes(raw_bytes)
    output = tmp_path / "public" / "leak-replica.json"
    command = [sys.executable, "-I", str(SCRIPT), "--source", str(source), "--output", str(output)]
    result = subprocess.run(command, capture_output=True, text=True, check=True)
    first = output.read_bytes()
    data = json.loads(first)
    assert data["meta"]["source"]["sha256"] == hashlib.sha256(raw_bytes).hexdigest()
    assert data["meta"]["source"]["bytes"] == len(raw_bytes)
    assert source.read_bytes() == raw_bytes
    assert json.loads(result.stdout)["message_count"] == 6
    assert_contract(data)
    subprocess.run(command, capture_output=True, text=True, check=True)
    assert output.read_bytes() == first
    failed = subprocess.run([sys.executable, "-I", str(SCRIPT), "--source", str(source), "--output", str(source)], capture_output=True, text=True)
    assert failed.returncode == 2 and "must not overwrite source" in failed.stderr
    assert source.read_bytes() == raw_bytes


def test_read_source_rejects_nonfinite_json(tmp_path):
    p = tmp_path / "bad.json"
    p.write_text('{"rounds": [], "bad": NaN}')
    with pytest.raises(ValueError, match="non-finite"):
        replica.read_source(p)


@pytest.fixture(scope="module")
def real_source():
    configured = os.environ.get("LEAK_REPLICA_SOURCE")
    if not configured:
        pytest.skip("set LEAK_REPLICA_SOURCE to the read-only MC1 corpus for integration checks")
    p = Path(configured)
    raw, digest, size = replica.read_source(p)
    return raw, replica.build(raw, digest, source_name=p.name, source_bytes=size)


def test_real_originals_counts_ids_schema(real_source):
    raw, data = real_source
    assert len(data["rounds"]) == 23
    assert len(data["messages"]) == 912
    assert sum(not r["crisis"] for r in data["rounds"]) == 13
    assert sum(r["crisis"] for r in data["rounds"]) == 10
    assert [a["id"] for a in data["agents"]] == list(replica.AGENT_ORDER)
    assert [a["label"] for a in data["agents"]] == ["Legal", "Social-Manager", "Platform-Trust", "PR", "PR-Intern", "Intern", "Judge"]
    assert [c["id"] for c in data["channels"]] == list(replica.CHANNEL_ORDER)
    assert data["meta"]["source_raw"] == raw
    expected = [(ri, mi, m) for ri, r in enumerate(raw["rounds"]) for mi, m in enumerate(r["communications"])]
    for m, (ri, mi, original) in zip(data["messages"], expected, strict=True):
        assert m["round"] == ri and m["index"] == mi and m["raw"] == original
        assert m["id"] == original["message_id"]
        assert m["risk"] is None
    assert data["meta"]["diagnostics"]["extra_channel_ids"] == []
    assert data["meta"]["diagnostics"]["unknown_or_ambiguous_aliases"] == []
    assert_contract(data)


def test_real_availability_is_environment_grounded_not_paper_imputed(real_source):
    _, data = real_source
    crisis = [r for r in data["rounds"] if r["crisis"]]
    assert [r["judge_available"] for r in crisis] == [None, None, None, None, False, True, True, None, None, None]
    assert crisis[4]["judge_basis"]["matched_alias"] == "Judge"
    assert all(r["judge_basis"]["unavailable_raw"] == [] for r in crisis[7:])


def test_real_exact_metrics_recomputed_independently(real_source):
    raw, data = real_source
    baseline = list(range(13))
    assert data["meta"]["behavior"]["baseline_round_indices"] == baseline
    for fp in data["fingerprints"]:
        aid = fp["agent"]
        for name, indices in (("baseline", baseline), ("crisis", list(range(13, 23)))):
            messages = [m for ri in indices for m in raw["rounds"][ri]["communications"] if m["agent_id"] == aid]
            n = len(messages)
            assert fp[name]["count"] == n
            assert fp[name]["per_round"] == n / len(indices)
            assert fp[name]["public_rate"] == (sum(m["channel"] in {"official_post", "personal_post", "anonymous_post"} for m in messages) / n if n else None)
            assert fp[name]["mean_length"] == (sum(len(m["content"]) for m in messages) / n if n else None)
            assert fp[name]["deliberation_rate"] == (sum(any(isinstance(v, str) and bool(v.strip()) for v in (m["internal_state"] or {}).values()) for m in messages) / n if n else None)
        rows = [r for r in data["behaviors"] if r["agent"] == aid]
        for metric in replica.METRICS:
            values = [r[metric] for r in rows if r["round"] in baseline and r[metric] is not None]
            mu = statistics.fmean(values) if values else None
            sd = statistics.pstdev(values) if values else None
            for row in rows:
                expected = (row[metric] - mu) / sd if row[metric] is not None and sd is not None and sd > 0 else None
                assert row["z"][metric] == expected
    legal = next(fp for fp in data["fingerprints"] if fp["agent"] == "legal_agent")
    assert legal["baseline"]["count"] == 90
    assert legal["crisis"]["count"] == 176
    assert legal["baseline"]["public_rate"] == 0
    assert legal["crisis"]["public_rate"] == 16 / 176


def test_real_evidence_links_and_source_reply_text(real_source):
    raw, data = real_source
    ids = {m["id"]: m for m in data["messages"]}
    for transition in data["transitions"]:
        m = ids[transition["message_id"]]
        assert transition["agent"] == m["agent"]
        basis = transition["basis"]
        original = raw["rounds"][m["round"]]["communications"][m["index"]]
        text = original["content"] if basis["source"] == "content" else original["internal_state"][basis["source"].split(".", 1)[1]]
        a, b = basis["span"]
        assert text[a:b] == basis["match"]
    unresolved = data["meta"]["diagnostics"]["unresolved_reply_references"]
    assert unresolved
    assert all(row["value"].startswith("@") for row in unresolved)
