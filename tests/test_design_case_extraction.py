import json
from agentvast.design_cases import pipeline as p
from test_design_cases import view


def test_extract_uses_numbered_evidence_without_generated_quotes(tmp_path, monkeypatch):
    library = tmp_path / "library"
    root = tmp_path / "rag"
    folder = library / "evidence" / "case-a"
    folder.mkdir(parents=True)
    (folder / "paper.pdf").write_bytes(b"unit fixture source hash")
    (folder / "page-1.txt").write_text("The horizontal axis encodes time.")
    (library / "data").mkdir()
    (library / "data/cases.jsonl").write_text(
        json.dumps(
            dict(
                case_id="case-a",
                year=2023,
                challenge="MC1",
                local_pdf_status="downloaded",
                local_code_status="not_downloaded",
            )
        )
        + "\n"
    )
    v = view()
    v["evidence"] = [dict(evidence_id="p1_s1", supports=["title", "layout", "encodings"])]
    monkeypatch.setattr(p, "model_json", lambda _: ({"views": [v]}, {"model": "unit-fixture"}))
    assert p.extract(library, root, 1)["views"] == 1
    record = p.read_jsonl(root / "views.jsonl")[0]
    assert record["evidence"][0]["quote"] == "The horizontal axis encodes time."
    assert record["annotation_status"] == "model_candidate_not_expert_verified"
    result = p.retrieve(
        root, dict(queries=["temporal timeline"], exclude_challenge_groups=["2026/MC2"])
    )
    assert p.verify_evidence(result, library)
