import copy

import pytest
from agentvast.observer.trace_builder import (
    is_human_prompt,
    skill_invocation_ids,
    skill_command_text,
)
from agentvast.observer.live_trace import sync_live_trace
from agentvast.observer.trace_builder import load_observer_trace
from test_live_trace import live, append, final, hook


def command(name="/agentvast-observer:vis-design-rag", args="分析通信", uuid="u1", prompt_id="p1"):
    return {
        "type": "user",
        "uuid": uuid,
        "promptId": prompt_id,
        "origin": {"kind": "human"},
        "timestamp": "2026-10-27T00:00:00Z",
        "message": {
            "content": f"<command-message>{name[1:]}</command-message>\n<command-name>{name}</command-name>\n<command-args>{args}</command-args>"
        },
    }


def companion(parent="u1"):
    return {
        "type": "user",
        "uuid": "meta-" + parent,
        "parentUuid": parent,
        "isMeta": True,
        "turnCompanion": True,
        "message": {"content": [{"type": "text", "text": "Skill body"}]},
    }


def test_skill_task_requires_human_origin_and_execution_evidence():
    task = command()
    meta = companion()
    assert not is_human_prompt(task)
    ids = skill_invocation_ids([task, meta])
    assert ids == {"u1"} and is_human_prompt(task, ids)
    assert not is_human_prompt(meta, ids)
    system = copy.deepcopy(task)
    system["origin"] = {"kind": "system"}
    assert not skill_invocation_ids([system, meta])
    nested = copy.deepcopy(meta)
    nested["sourceToolUseID"] = "tool-1"
    assert not skill_invocation_ids([task, nested])


@pytest.mark.parametrize(
    "name", ["/reload-plugins", "/reload-skills", "/exit", "/compact", "/model", "/clear"]
)
def test_management_commands_remain_excluded(name):
    task = command(name, args="")
    assert skill_command_text(task) is None
    assert skill_invocation_ids([task, companion()]) == set()


def test_hook_can_confirm_skill_when_companion_not_exported():
    task = command("/custom-design")
    hooks = [
        {
            "raw_payload": {
                "hook_event_name": "UserPromptSubmit",
                "prompt_id": "p1",
                "prompt": "/custom-design 分析通信",
            }
        }
    ]
    assert skill_invocation_ids([task], hooks) == {"u1"}
    hooks[0]["raw_payload"]["prompt_id"] = "other"
    assert skill_invocation_ids([task], hooks) == set()


def test_skill_tasks_form_turns_and_stop_pairs_by_prompt_id(live):
    session, root, source = live
    append(
        source, command("/reload-plugins", args="", uuid="admin"), command(), companion(), final()
    )
    hook(
        live,
        "UserPromptSubmit",
        prompt="/agentvast-observer:vis-design-rag 分析通信",
        prompt_id="p1",
    )
    hook(live, "Stop", prompt_id="p1", last_assistant_message="已完成")
    sync_live_trace(session, root, now=100)
    state = sync_live_trace(session, root, now=102)
    assert len(state["turns"]) == 1 and state["turns"][0]["execution_state"] == "completed"
    trace = load_observer_trace(session, root)
    assert trace["turns"][0]["prompt"] == "/agentvast-observer:vis-design-rag 分析通信"
    assert trace["events"][0]["event_subtype"] == "skill_invocation"
    assert all(e["scope"].get("turn_id") == trace["turns"][0]["turn_id"] for e in trace["events"])
    # An existing capture with obsolete projection is rebuilt without new bytes.
    from agentvast.observer.store import _write_json_atomic

    state["projection_version"] = 0
    _write_json_atomic(root / session / "live/state.json", state)
    next_state = sync_live_trace(session, root, now=103)
    assert next_state["trace_revision"] == state["trace_revision"] + 1
    assert next_state["turns"][0]["revision"] == state["turns"][0]["revision"]


def test_followup_skill_invocations_stay_separate_turns(live):
    session, root, source = live
    append(source, command(), companion(), final())
    hook(
        live,
        "UserPromptSubmit",
        prompt_id="p1",
        prompt="/agentvast-observer:vis-design-rag 分析通信",
    )
    hook(live, "Stop", prompt_id="p1", last_assistant_message="已完成")
    append(
        source,
        command("/custom-design", args="继续画图", uuid="u2", prompt_id="p2"),
        companion("u2"),
        final(uuid="f2", parent="u2", text="第二轮完成"),
    )
    hook(live, "UserPromptSubmit", prompt_id="p2", prompt="/custom-design 继续画图")
    hook(live, "Stop", prompt_id="p2", last_assistant_message="第二轮完成")
    sync_live_trace(session, root, now=100)
    state = sync_live_trace(session, root, now=102)
    assert len(state["turns"]) == 2
    assert all(t["execution_state"] == "completed" for t in state["turns"])
    trace = load_observer_trace(session, root)
    assert not set(trace["turns"][0]["event_ids"]) & set(trace["turns"][1]["event_ids"])
