import json
import os
from pathlib import Path
import subprocess
import sys

import pytest
from agentvast.design_cases import cli, pipeline
from test_design_cases import seed, view


@pytest.fixture
def corpus(tmp_path):
    root = tmp_path / "rag with spaces"
    library = tmp_path / "evidence with spaces"
    folder = library / "case"
    folder.mkdir(parents=True)
    (folder / "paper.pdf").write_bytes(b"unit test source fixture")
    (folder / "page-1.txt").write_text("The horizontal axis encodes time.")
    v = view()
    v.update(source_pdf="case/paper.pdf", source_pdf_sha256=pipeline.sha(folder / "paper.pdf"))
    v["evidence"][0].update(
        text_path="case/page-1.txt", text_sha256=pipeline.sha(folder / "page-1.txt")
    )
    seed(root, [v])
    return root, library


def test_offline_tools_status_search_evidence_do_not_call_model(corpus, capsys, monkeypatch):
    root, library = corpus

    def fail(*args, **kwargs):
        raise AssertionError("Offline Claude tools must not call a second model")

    monkeypatch.setattr(pipeline, "model_json", fail)
    shared = ["--root", str(root), "--library", str(library)]
    assert cli.main(["status", *shared]) == 0
    assert json.loads(capsys.readouterr().out)["ready"]
    assert cli.main(["search", *shared, "--query", "temporal timeline"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["candidates"][0]["view"]["view_id"] == "v1"
    assert result["task"]["exclude_challenge_groups"] == []
    assert cli.main(["evidence", *shared, "--view", "v1"]) == 0
    evidence = json.loads(capsys.readouterr().out)
    assert Path(evidence["source_pdf"]).is_absolute()
    assert Path(evidence["page_text_paths"][0]).read_text() == "The horizontal axis encodes time."


def test_missing_and_changed_evidence_returns_error(corpus, capsys):
    root, library = corpus
    shared = ["--root", str(root), "--library", str(library)]
    assert cli.main(["evidence", *shared, "--view", "unknown"]) == 1
    assert "Unknown view_id" in capsys.readouterr().err
    (library / "case/page-1.txt").write_text("changed source")
    assert cli.main(["search", *shared, "--query", "temporal"]) == 1
    assert "Evidence changed" in capsys.readouterr().err


def test_chinese_only_query_has_actionable_error(corpus, capsys):
    root, library = corpus
    assert (
        cli.main(["search", "--root", str(root), "--library", str(library), "--query", "分析通信"])
        == 1
    )
    assert "English abstract queries" in capsys.readouterr().err


@pytest.mark.parametrize("plugin", ["claude-plugin", "claude-observer-plugin"])
def test_plugin_helper_works_from_analysis_project_without_pythonpath(corpus, tmp_path, plugin):
    root, library = corpus
    script = (
        Path(__file__).resolve().parents[1] / plugin / "skills/vis-design-rag/scripts/design_rag.py"
    )
    cwd = tmp_path / "analysis project"
    cwd.mkdir()
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    run = subprocess.run(
        [sys.executable, str(script), "status", "--root", str(root), "--library", str(library)],
        cwd=cwd,
        env=env,
        text=True,
        capture_output=True,
        timeout=15,
    )
    assert run.returncode == 0, run.stderr
    assert json.loads(run.stdout)["views"] == 1


def test_default_paths_do_not_depend_on_claude_working_directory(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("AGENTVAST_DESIGN_RAG_ROOT", raising=False)
    monkeypatch.delenv("AGENTVAST_DESIGN_LIBRARY_ROOT", raising=False)
    root, library = cli.locations()
    assert root.name == "vast_design_rag_v0_1"
    assert library.name == "vast_design_case_library_v0_4"
