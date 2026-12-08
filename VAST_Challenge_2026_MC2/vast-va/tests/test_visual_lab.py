"""Evidence scope and time alignment must hold before drawing the prototype."""
import importlib.util
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location("visual_lab", Path(__file__).parents[1] / "scripts/build_visual_lab.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def event(id, when, kind, details, parties=None):
    return {"id": id, "when": when, "short_name": kind, "details": details,
            "parties": parties or ["Agent/person:a", "Agent/person:b"]}


def anchors():
    return [event(i, 172800 + i, "saidit_post", {"content_source": name + ".txt"})
            for i, name in enumerate(module.TOPICS)]


def test_scope_uses_exact_structured_references_not_prose_or_shared_actors():
    rows = anchors() + [
        event(10, 172790, "queue_subordinate_task", {"target_agent": "Agent/person:b", "args": {"path": "SwiftWren_further_instructions.md"}}),
        event(11, 172791, "check_email", {"body": "SwiftWren.txt"}),
        event(12, 172792, "read_file", {"target": "backup/SwiftWren.txt"}),
        event(13, 172793, "read_file", {"target": "SwiftWren.txt.bak"}),
    ]
    result = module.build(rows, "digest")
    topic = result["topics"][2]
    assert [e["id"] for e in topic["events"]] == [10, 2]
    # Preserve explicit task details; a request must not become a successful read.
    assert topic["events"][0]["short_name"] == "queue_subordinate_task"
    assert "read_file" not in topic["counts"]
    assert topic["events"][0]["json_index"] == 3
    assert [d["system_events"] for d in result["days"]] == [4, 3]
    assert sum(d["system_events"] for d in result["days"]) == len(rows)


def test_sorting_uses_record_time_and_keeps_provenance_and_missing_creation():
    rows = anchors() + [event(50, 172802, "delete_file", {"target": "HiddenOrca.txt"}),
                        event(99, 172798, "queue_subordinate_task", {"args": {"path": "HiddenOrca_further_instructions.md"}})]
    result = module.build(rows, "digest")
    topic = result["topics"][0]
    assert [e["id"] for e in topic["events"]] == [99, 0, 50]
    assert topic["anchor_time"] == 172800
    assert topic["events"][-1]["when"] - topic["anchor_time"] == 2
    assert "create_file" not in topic["counts"]
    assert result["source"] == {"sha256": "digest", "event_count": len(rows)}
    assert "json_index" not in rows[-1]  # original records remain untouched


def test_ambiguous_posting_anchor_is_not_silently_selected():
    with pytest.raises(ValueError, match="one file-backed posting anchor"):
        module.build(anchors() + [event(90, 172850, "saidit_post", {"content_source": "SwiftWren.txt"})], "digest")
