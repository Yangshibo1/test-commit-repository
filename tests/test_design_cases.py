import copy
import json
from pathlib import Path

import pytest
from agentvast.design_cases import pipeline as p


def view(identifier="v1", year=2023):
    return dict(
        view_id=identifier,
        case_id=identifier,
        year=year,
        challenge_group=f"{year}/MC1",
        title="Temporal event timeline",
        task_tags=["compare_temporal_patterns"],
        data_shapes=["temporal", "event_table"],
        mechanisms=["time_alignment"],
        data_requirements=["timestamp"],
        layout="aligned time",
        encodings=["horizontal time"],
        interactions=[],
        limitations=["time is not causality"],
        evidence=[
            dict(
                page=1, quote="The horizontal axis encodes time.", supports=["layout", "encodings"]
            )
        ],
    )


def seed(tmp_path, views):
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / "views.jsonl").write_text("".join(json.dumps(v) + "\n" for v in views))
    p.index(tmp_path / "index.sqlite3", views)


def task():
    return dict(
        queries=["temporal event timeline"],
        exclude_challenge_groups=["2026/MC1"],
        task_tags=["compare_temporal_patterns"],
        data_shapes=["temporal"],
        mechanisms=["time_alignment"],
    )


def test_source_quotes_allow_spacing_but_reject_hallucinations():
    v = view()
    assert p.validate_view(v, {1: "The horizontal\naxis encodes time."})
    v["evidence"][0]["quote"] = "An invented claim about time."
    with pytest.raises(ValueError, match="match"):
        p.validate_view(v, {1: "The horizontal axis encodes time."})


def test_unsupported_layout_and_unknown_tags_are_rejected():
    v = view()
    v["evidence"][0]["supports"] = []
    with pytest.raises(ValueError, match="supporting"):
        p.validate_view(v, {1: "The horizontal axis encodes time."})
    v = view()
    v["mechanisms"] = ["magic chart"]
    with pytest.raises(ValueError, match="vocabulary"):
        p.validate_view(v, {1: "The horizontal axis encodes time."})


def test_same_challenge_excluded_before_ranking_and_sql_query_is_safe(tmp_path):
    records = [view("test" + str(i), 2026) for i in range(25)] + [view("train")]
    seed(tmp_path, records)
    t = task()
    t["queries"] = ['temporal " OR * event; DROP TABLE views']
    result = p.retrieve(tmp_path, t)
    assert result["eligible_views"] == 1 and result["excluded_views"] == 25
    assert result["candidates"][0]["view"]["view_id"] == "train"


def test_candidates_limit_per_work_and_cross_domain_task_tags(tmp_path):
    records = [view(str(i)) for i in range(6)]
    for v in records[:4]:
        v["case_id"] = "same-paper"
    seed(tmp_path, records)
    result = p.retrieve(tmp_path, task(), top_k=5)
    assert sum(c["view"]["case_id"] == "same-paper" for c in result["candidates"]) <= 2


def test_source_change_invalidates_retrieved_evidence(tmp_path):
    (tmp_path / "paper.pdf").write_bytes(b"test file fixture, not a real PDF")
    (tmp_path / "page.txt").write_text("The horizontal axis encodes time.")
    v = view()
    v.update(source_pdf="paper.pdf", source_pdf_sha256=p.sha(tmp_path / "paper.pdf"))
    v["evidence"][0].update(text_path="page.txt", text_sha256=p.sha(tmp_path / "page.txt"))
    result = {"candidates": [{"view": v}]}
    assert p.verify_evidence(result, tmp_path)
    (tmp_path / "page.txt").write_text("Source silently replaced")
    with pytest.raises(ValueError, match="changed"):
        p.verify_evidence(result, tmp_path)


def test_no_implicit_test_split(tmp_path):
    with pytest.raises(ValueError, match="holdout"):
        p.retrieve(tmp_path, {"queries": ["events"]})


def test_real_profile_counts_directions_only_when_explicit(tmp_path):
    events = [
        dict(
            id=1, when=10, short_name="sent", parties=["A", "B"], details={"from": "A", "to": "B"}
        ),
        dict(id=2, when=20, short_name="meeting", parties=["A", "C"], details={}),
    ]
    file = tmp_path / "events.json"
    file.write_text(json.dumps({"events": events}))
    result = p.profile_events(file)
    assert result["event_count"] == 2 and result["entity_count"] == 3
    assert result["events_with_explicit_from_to"] == 1


def test_adaptation_rejects_invented_fields_and_references(tmp_path, monkeypatch):
    v = view()
    result = {
        "task": {"dataset_profile": {"fields": {"timestamp": "when"}}},
        "candidates": [{"view": v}],
    }
    reuse = {
        "view_id": "v1",
        "reusable_mechanisms": ["time_alignment"],
        "field_bindings": {"time": "when"},
        "evidence_refs": [{"view_id": "v1", "evidence_index": 0}],
    }
    value = {"plans": [{"reused_views": [reuse]}, {"reused_views": [copy.deepcopy(reuse)]}]}
    monkeypatch.setattr(p, "model_json", lambda _: (value, {}))
    p.adapt(result, tmp_path / "adapt.json")
    reuse["field_bindings"]["time"] = "imaginary_score"
    with pytest.raises(ValueError, match="Invented"):
        p.adapt(result, tmp_path / "adapt.json")
    reuse["field_bindings"]["time"] = "when"
    reuse["evidence_refs"][0]["evidence_index"] = 100
    with pytest.raises(ValueError, match="reference"):
        p.adapt(result, tmp_path / "adapt.json")
