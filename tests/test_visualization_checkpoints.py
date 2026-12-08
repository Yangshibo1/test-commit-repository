import pytest

from agentvast.visualization import checkpoints as cp
from agentvast.visualization.workflow import read, write
from test_visualization_workflow import ready, brief, design, review


@pytest.fixture
def interactive(ready):
    store, _, source, bundle = ready
    run = store.init(source, brief(source), interactive=True)["run_id"]
    return store, run, bundle


def payload(stage, spec=None):
    return {
        "problem": dict(question="Compare the two episodes", scope="All two records", finding="An exploratory comparison", limitations=["Not causal"]),
        "abstraction": dict(tasks=[{"operation": "compare", "target": "event times"}], data_objects=["events", "episodes"],
                            fields=[dict(name="seconds", type="quantitative", role="relative time"), dict(name="topic", type="nominal", role="episode")],
                            transformations=[], limitations=["No causal conclusion"]),
        "encoding": dict(candidates=(spec or design())["candidates"], encodings=(spec or design())["encodings"], rationale="Shared scale", interactions=["Select mark"]),
        "prototype": dict(summary="Rendered comparison", evaluation="Actual review required separately", changes=["Initial figure"]),
    }[stage]


def present(store, run, stage, spec=None):
    state = cp.status(store, run)
    return cp.present(store, run, stage, payload(stage, spec), state["state_version"])


def accept(store, run, stage, shown):
    return cp.respond(store, run, stage, {"decision": "accept", "user_message": "UNIT TEST synthetic reply; not real user approval"},
                      cp.status(store, run)["state_version"], shown["presentation_digest"])


def framing(store, run):
    a = present(store, run, "problem")
    b = present(store, run, "abstraction")
    accept(store, run, "problem", a)
    accept(store, run, "abstraction", b)


def test_prepared_drafts_are_not_user_confirmation(interactive):
    store, run, _ = interactive
    a = present(store, run, "problem")
    b = present(store, run, "abstraction")
    with pytest.raises(ValueError, match="Waiting for user"):
        store.design(run, design(), 0)
    with pytest.raises(ValueError, match="Waiting for user"):
        accept(store, run, "abstraction", b)
    state = accept(store, run, "problem", a)
    assert state["next_checkpoint"] == "abstraction" and state["next_action"] == "wait_for_user"
    accept(store, run, "abstraction", b)
    store.design(run, design(), 0)


def test_encoding_acceptance_is_bound_to_actual_spec(interactive):
    store, run, bundle = interactive
    framing(store, run)
    store.design(run, design(), 0)
    with pytest.raises(ValueError, match="encoding"):
        store.commit(run, bundle, 0)
    shown = present(store, run, "encoding")
    updated = design()
    updated["style"]["accent"] = "#f00"
    store.design(run, updated, 0)
    with pytest.raises(ValueError, match="stale"):
        accept(store, run, "encoding", shown)
    shown = present(store, run, "encoding", updated)
    accept(store, run, "encoding", shown)
    assert store.commit(run, bundle, 0)["revision"] == 1


def test_revise_invalidates_downstream_and_preserves_reply(interactive):
    store, run, _ = interactive
    framing(store, run)
    store.design(run, design(), 0)
    enc = present(store, run, "encoding")
    accept(store, run, "encoding", enc)
    abstraction = present(store, run, "abstraction")
    assert cp.status(store, run)["checkpoints"]["encoding"]["status"] == "stale"
    reply = {"decision": "revise", "user_message": "UNIT TEST: compare agents instead of episodes"}
    result = cp.respond(store, run, "abstraction", reply, cp.status(store, run)["state_version"], abstraction["presentation_digest"])
    assert result["checkpoints"]["abstraction"]["status"] == "changes_requested"
    with pytest.raises(ValueError, match="abstraction"):
        store.design(run, design(), 0)
    journal = sorted((store.folder(run) / "interactions").glob("*.json"))
    assert read(journal[-1])["reply"] == reply


def test_replies_cannot_confirm_old_presentation_or_old_state(interactive):
    store, run, _ = interactive
    first = present(store, run, "problem")
    second = present(store, run, "problem")
    with pytest.raises(ValueError, match="Stale interaction"):
        cp.respond(store, run, "problem", {"decision": "accept", "user_message": "TEST"}, 1, second["presentation_digest"])
    with pytest.raises(ValueError, match="current displayed"):
        accept(store, run, "problem", first)


def test_finalization_requires_current_prototype_confirmation(interactive):
    store, run, bundle = interactive
    framing(store, run)
    store.design(run, design(), 0)
    shown = present(store, run, "encoding")
    accept(store, run, "encoding", shown)
    rec = store.commit(run, bundle, 0)
    store.evaluate(run, review(rec), 1)
    with pytest.raises(ValueError, match="prototype"):
        store.finish(run, 1)
    proto = present(store, run, "prototype")
    accept(store, run, "prototype", proto)
    assert store.finish(run, 1)["revision"] == 1
    store.design(run, design(), 1)
    rec2 = store.commit(run, bundle, 1, {"request": "UNIT TEST: refine labels"})
    store.evaluate(run, review(rec2), 2)
    assert cp.status(store, run)["next_checkpoint"] == "prototype"
    assert cp.status(store, run)["next_action"] == "prepare_presentation"
    with pytest.raises(ValueError, match="another rendered"):
        store.finish(run, 2)


def test_abstract_fields_and_presentation_integrity(interactive):
    store, run, _ = interactive
    present(store, run, "problem")
    value = payload("abstraction")
    value["fields"][0]["name"] = "invented"
    with pytest.raises(ValueError, match="existing data fields"):
        cp.present(store, run, "abstraction", value, 1)
    state = cp.status(store, run)
    path = store.folder(run) / state["checkpoints"]["problem"]["document"]
    write(path, {"changed": True})
    with pytest.raises(ValueError, match="presentation changed"):
        cp.status(store, run)
