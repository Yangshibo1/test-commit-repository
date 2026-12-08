import base64
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from agentvast.visualization.workflow import DIMENSIONS, Workflow, read, write


def brief(path):
    return dict(subtask_id="s1", question="Compare events", finding="A candidate repeated pattern",
                finding_status="supported", data_preparation="Keep all records; convert relative seconds",
                evidence=[dict(path=str(path), locator="rows 1–2")], limitations=["Not causal"])


def design():
    return dict(task_abstraction="Compare timings", data_abstraction="Quantitative x, categorical group",
                visual_goal="Reveal repeated offsets", layout="Common scale across lanes",
                expected_focal_point="Zero offset", candidates=[dict(id=c, chart_family=c, rationale="Fits task", risk="Density") for c in ["aligned", "matrix"]],
                selected_candidate="aligned", encodings={"x": {"field": "seconds", "meaning": "Relative seconds"}, "y": {"field": "topic", "meaning": "Episode"}},
                transformations=[], annotations=[], interactions=["Select mark"], preserve=["Common scale"],
                style={"accent": "#e36749"}, case_grounding=[], no_case_reason="No applicable case in this test")


def structured_abstraction():
    return {
        "task": {
            "purpose": "present", "goal": "Compare observed timings in the two episodes.",
            "primary_task": "compare-timings",
            "operations": [{
                "id": "compare-timings", "action": "compare", "target_kind": "pattern",
                "target": "Event position in the two episodes",
                "description": "Compare offsets across event groups on a common reference.",
                "comparison_basis": "Seconds relative to the anchor within each episode.",
                "inputs": ["events"], "output": "Earlier and later offsets",
                "success_criterion": "Can the reader say which recorded event occurs earlier?",
                "depends_on": [],
            }],
        },
        "data": {
            "structures": ["table", "sequence"], "grain": "One observed event in one episode.",
            "key_fields": ["__row_id"],
            "attributes": [
                {"field": "__row_id", "type": "nominal", "role": "identifier", "meaning": "Snapshot row identifier"},
                {"field": "topic", "type": "nominal", "role": "group", "meaning": "Episode identifier"},
                {"field": "seconds", "type": "quantitative", "role": "order", "semantic": "temporal",
                 "meaning": "Event offset", "unit": "seconds", "reference": "Episode anchor"},
            ],
            "requirements": [{
                "id": "events", "kind": "entity", "status": "available", "meaning": "Observed episode events",
                "basis": "Input view includes episode and offset.", "fields": ["topic", "seconds"],
            }],
            "constraints": ["These offsets do not establish causal links."],
        },
    }


def supported_design():
    spec = design()
    for candidate in spec["candidates"]:
        candidate["supports_tasks"] = ["compare-timings"]
    return spec


def review(record):
    return dict(artifact_digest=record["artifact_digest"], reviewer="test reviewer", method="human_review",
                checks=dict(data_verified=True, render_inspected=True, interactions_tested=True),
                dimensions={k: dict(score=.9, evidence="Observable check for " + k) for k in DIMENSIONS},
                issues=[], verdict="ready")


@pytest.fixture
def ready(tmp_path):
    source = tmp_path / "input.csv"
    source.write_text("topic,seconds\nA,-2\nB,0\n")
    store = Workflow(tmp_path)
    run = store.init(source, brief(source))
    run_id = run["run_id"]
    store.design(run_id, design(), 0)
    bundle = tmp_path / "working"
    bundle.mkdir()
    (bundle / "chart.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><circle id="mark-1" data-row-id="row_1" cx="20" cy="20" r="5"/><circle id="mark-2" data-row-id="row_2" cx="80" cy="80" r="5"/></svg>')
    (bundle / "preview.png").write_bytes(base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII="))
    (bundle / "index.html").write_text("<html>fixture preview</html>")
    (bundle / "render.mjs").write_text("// local fixture renderer")
    return store, run_id, source, bundle


def test_handoff_requires_evidence_for_supported_claim_and_preserves_snapshot(tmp_path):
    source = tmp_path / "data.json"
    source.write_text('[{"topic":"A","seconds":0}]')
    store = Workflow(tmp_path)
    request = brief(source)
    request["evidence"] = []
    with pytest.raises(ValueError, match="source evidence"):
        store.init(source, request)
    request["finding_status"] = "exploration"
    run = store.init(source, request)
    source.write_text("changed")
    folder, _ = store.state(run["run_id"])
    assert read(folder / "data.json")[0]["topic"] == "A"
    write(folder / "data.json", [])
    with pytest.raises(ValueError, match="Snapshot changed"):
        store.state(run["run_id"])


def test_wrong_fields_and_invented_case_are_rejected(ready):
    store, run, _, _ = ready
    spec = design()
    spec["encodings"]["x"]["field"] = "invented"
    with pytest.raises(ValueError, match="unknown field"):
        store.design(run, spec, 0)
    spec = design()
    spec["case_grounding"] = [dict(view_id="invented", adaptation="Use it", evidence_indices=[0])]
    with pytest.raises(ValueError, match="unknown retrieved"):
        store.design(run, spec, 0)


def test_commit_is_immutable_and_stale_writer_cannot_overwrite(ready):
    store, run, _, bundle = ready
    record = store.commit(run, bundle, 0)
    (bundle / "index.html").write_text("working copy changed")
    _, version, frozen = store.version(run, 1)
    assert "fixture" in (version / "bundle/index.html").read_text()
    assert frozen["artifact_digest"] == record["artifact_digest"]
    with pytest.raises(ValueError, match="Stale base"):
        store.commit(run, bundle, 0)
    (version / "bundle/chart.svg").write_text("changed")
    with pytest.raises(ValueError, match="Version artifact changed"):
        store.version(run, 1)


def test_unknown_row_reference_and_duplicate_element_ids_block_commit(ready):
    store, run, _, bundle = ready
    path = bundle / "chart.svg"
    original = path.read_text()
    path.write_text(original.replace('row_2', 'row_999'))
    with pytest.raises(ValueError, match="outside"):
        store.commit(run, bundle, 0)
    path.write_text(original.replace('id="mark-2"', 'id="mark-1"'))
    with pytest.raises(ValueError, match="unique stable"):
        store.commit(run, bundle, 0)


def test_high_scores_do_not_override_failed_checks_or_wrong_artifact(ready):
    store, run, _, bundle = ready
    record = store.commit(run, bundle, 0)
    report = review(record)
    report["artifact_digest"] = "wrong version"
    with pytest.raises(ValueError, match="another rendered"):
        store.evaluate(run, report, 1)
    report = review(record)
    report["checks"]["data_verified"] = False
    store.evaluate(run, report, 1)
    with pytest.raises(ValueError, match="Cannot finalize"):
        store.finish(run, 1)
    report = review(record)
    report["issues"] = [dict(severity="high", target="#mark-1", message="Misleading scale", fix="Use common scale")]
    store.evaluate(run, report, 1)
    with pytest.raises(ValueError, match="Cannot finalize"):
        store.finish(run, 1)
    assert store.patch_plan(run, 1)["must_fix"][0]["target"] == "#mark-1"


def test_natural_feedback_revision_retains_parent_and_invalidates_old_completion(ready):
    store, run, _, bundle = ready
    first = store.commit(run, bundle, 0)
    store.evaluate(run, review(first), 1)
    assert store.finish(run, 1)["revision"] == 1
    store.design(run, design(), 1)
    with pytest.raises(ValueError, match="natural-language feedback"):
        store.commit(run, bundle, 1)
    second = store.commit(run, bundle, 1, {"request": "Make labels larger; preserve the scale"})
    assert second["parent"] == 1
    folder, manifest = store.state(run)
    assert "final_revision" not in manifest
    assert read(folder / "versions/2/feedback.json")["request"].startswith("Make labels")
    with pytest.raises(ValueError, match="not been reviewed"):
        store.finish(run, 2)
    store.evaluate(run, review(second), 2)
    assert store.finish(run, 2)["revision"] == 2


def test_review_validation_and_revision_budget(ready):
    store, run, _, bundle = ready
    record = store.commit(run, bundle, 0)
    report = review(record)
    report["dimensions"]["readability"]["score"] = float("nan")
    with pytest.raises(ValueError, match="finite"):
        store.evaluate(run, report, 1)
    for base in (1, 2):
        store.design(run, design(), base)
        store.commit(run, bundle, base, {"request": "Refine labels"})
    store.design(run, design(), 3)
    with pytest.raises(ValueError, match="budget exhausted"):
        store.commit(run, bundle, 3, {"request": "More refinements"})


def test_restore_creates_new_history_entry_instead_of_overwriting(ready):
    store, run, _, bundle = ready
    store.commit(run, bundle, 0)
    store.design(run, design(), 1)
    (bundle / "index.html").write_text("new working version")
    store.commit(run, bundle, 1, {"request": "Revise presentation"})
    restored = store.restore(run, 1, 2)
    assert restored["revision"] == 3 and restored["parent"] == 2
    _, version, _ = store.version(run, 3)
    assert "fixture" in (version / "bundle/index.html").read_text()
    assert "new working" in (store.folder(run) / "versions/2/bundle/index.html").read_text()
    with pytest.raises(ValueError, match="not been reviewed"):
        store.finish(run, 3)


def test_main_context_reconstructs_changes_and_all_review_reports(ready):
    from agentvast.visualization.main_context import pack

    store, run, _, bundle = ready
    first = store.commit(run, bundle, 0)
    first_review = review(first)
    first_review["verdict"] = "revise"
    store.evaluate(run, first_review, 1)
    latest_review = store.evaluate(run, review(first), 1)
    spec = design()
    spec["style"]["accent"] = "#123456"
    store.design(run, spec, 1)
    (bundle / "index.html").write_text("revised HTML")
    feedback = {"request": "突出发帖", "changes": ["加深强调色"], "preserved": ["共享时间轴"]}
    second = store.commit(run, bundle, 1, feedback)

    result = pack(store, run)
    assert result["head_revision"] == 2
    assert result["current_design"] == spec
    before, after = result["revisions"]
    assert before["latest_review_id"] == latest_review["review"]
    assert {item["report"]["verdict"] for item in before["reviews"]} == {"revise", "ready"}
    assert after["parent"] == 1 and after["artifact_digest"] == second["artifact_digest"]
    assert after["feedback"] == feedback
    assert after["changed_bundle_files"] == ["index.html"]
    assert after["changed_design_sections"] == ["style"]
    assert Path(after["artifacts"]["index.html"]).read_text() == "revised HTML"


def test_generate_can_retry_a_failed_renderer_and_archive_the_first_chart(tmp_path, capsys):
    from agentvast.visualization.cli import main
    from agentvast.visualization.render import renderer_info

    if not renderer_info()["ready"]:
        pytest.skip("D3/Sharp runtime unavailable")
    data = tmp_path / "view.csv"
    data.write_text("topic,seconds\nA,-2\nB,0\n")
    request = tmp_path / "request.json"
    write(request, {"brief": brief(data), "abstraction": structured_abstraction(),
                    "design": supported_design()})
    renderer = tmp_path / "draw.mjs"
    renderer.write_text("throw new Error('test renderer failure');")
    args = ["generate", "--project", str(tmp_path), "--file", str(request), "--renderer", str(renderer)]
    assert main(args + ["--data", str(data)]) == 1
    error = json.loads(capsys.readouterr().err)
    assert error["stage"] == "render" and "test renderer failure" in error["error"]
    run = error["run_id"]
    store = Workflow(tmp_path)
    assert store.state(run)[1]["head"] == 0
    data.write_text("topic,seconds\nDifferent,999\n")
    renderer.write_text("""
import fs from 'node:fs';
import path from 'node:path';
const [input, output] = process.argv.slice(2);
const rows = JSON.parse(fs.readFileSync(path.join(input, 'data.json')));
if (rows.length !== 2 || rows[0].topic !== 'A') throw Error('Input snapshot changed');
const svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 80 40">' +
  rows.map((row, i) => `<rect id="bar-${i}" data-row-id="${row.__row_id}" x="${i * 40}" y="5" width="30" height="30"/>`).join('') +
  '</svg>';
fs.writeFileSync(path.join(output, 'chart.svg'), svg);
fs.writeFileSync(path.join(output, 'index.html'), '<!doctype html>' + svg);
""")
    assert main(args + ["--run", run]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["run_id"] == run and result["revision"] == 1
    assert result["status"] == "awaiting_review" and result["row_count"] == 2
    assert read(result["abstraction_path"])["readiness"]["primary_task"] == "compare-timings"
    assert Path(result["artifacts"]["render.mjs"]).read_text() == renderer.read_text()
    png = Path(result["artifacts"]["preview.png"]).read_bytes()
    assert int.from_bytes(png[16:20], "big") == 80
    assert int.from_bytes(png[20:24], "big") == 40
    assert store.state(run)[1]["interactive"] is False


def test_missing_link_blocks_generation_before_retrieval_or_render(tmp_path, capsys):
    from agentvast.visualization.cli import main

    source = tmp_path / "input.csv"
    source.write_text("topic,seconds\nA,-2\nB,0\n")
    abstraction = structured_abstraction()
    task = abstraction["task"]["operations"][0]
    task.update(action="trace", target_kind="path", target="Who passed the file to whom",
                inputs=["events", "handoffs"])
    abstraction["data"]["requirements"].append({
        "id": "handoffs", "kind": "relationship", "relation_type": "explicit_link", "status": "missing",
        "fields": [], "meaning": "Directed handoff endpoints",
        "basis": "Sequence and episode exist, while the source and target of each handoff are missing.",
    })
    request = tmp_path / "request.json"
    write(request, {"brief": brief(source), "abstraction": abstraction, "design": supported_design(),
                    "case_task": {"queries": ["path tracing"], "exclude_challenge_groups": []}})
    assert main(["generate", "--project", str(tmp_path), "--data", str(source), "--file", str(request)]) == 1
    error = json.loads(capsys.readouterr().err)
    assert error["stage"] == "abstraction" and "handoffs" in error["error"]
    folder, manifest = Workflow(tmp_path).state(error["run_id"])
    assert manifest["status"] == "abstraction_blocked" and manifest["head"] == 0
    assert not (folder / "retrieval.json").exists()
    assert not (folder / "design.json").exists()


def test_revision_is_bound_to_the_abstracted_task_and_frozen_data(ready):
    from agentvast.visualization.main_context import pack

    store, _, source, bundle = ready
    run = store.init(source, brief(source), require_abstraction=True)["run_id"]
    with pytest.raises(ValueError, match="abstraction is required"):
        store.design(run, supported_design(), 0)
    abstraction = structured_abstraction()
    invalid = structured_abstraction()
    invalid["data"]["key_fields"] = ["invented_key"]
    with pytest.raises(ValueError, match="unknown entries"):
        store.save_abstraction(run, invalid)
    saved = store.save_abstraction(run, abstraction)
    with pytest.raises(ValueError, match="supports_tasks"):
        store.design(run, design(), 0)
    store.design(run, supported_design(), 0)
    record = store.commit(run, bundle, 0)
    assert record["files"]["abstraction.json"] == saved["digest"]
    store.evaluate(run, review(record), 1)
    store.design(run, supported_design(), 1)
    abstraction["task"]["operations"][0]["success_criterion"] = "Can the reader identify the largest absolute offset?"
    changed = store.save_abstraction(run, abstraction)
    with pytest.raises(ValueError, match="abstraction changed"):
        store.commit(run, bundle, 1, {"request": "Change the labels"})
    with pytest.raises(ValueError, match="current task/data abstraction"):
        store.finish(run, 1)
    context = pack(store, run)
    assert context["abstraction"]["digest"] == changed["digest"]
    assert read(context["revisions"][0]["abstraction_path"])["task"] != abstraction["task"]


@pytest.mark.parametrize("plugin", ["claude-plugin", "claude-observer-plugin"])
def test_claude_entry_point_works_outside_repository(plugin, tmp_path):
    helper = Path(__file__).parents[1] / plugin / "skills/visualize/scripts/visualize.py"
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    run = subprocess.run([sys.executable, str(helper), "doctor"], cwd=tmp_path, env=env, text=True, capture_output=True)
    assert run.returncode == 0, run.stderr
    result = json.loads(run.stdout)
    assert result["external_model_calls"] is False
    assert Path(result["render_starter"]).is_file()
