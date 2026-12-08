"""Generate the first chart from an analysis brief and a chosen visual design."""

from pathlib import Path
import subprocess

from .render import render_design
from .workflow import read, require, validate_brief


class GenerationError(ValueError):
    def __init__(self, stage, run_id, cause):
        super().__init__(str(cause))
        self.stage = stage
        self.run_id = run_id


def _brief_identity(brief):
    validate_brief(brief)
    return {
        **brief,
        "evidence": [
            {**{key: value for key, value in item.items() if key != "sha256"},
             "path": str(Path(item["path"]).expanduser().resolve())}
            for item in brief["evidence"]
        ],
    }


def generate_chart(store, request, *, data=None, preparation=None, run_id=None,
                   renderer=None, max_revisions=3, rag_root=None, library=None):
    stage = "input"
    try:
        require(isinstance(request, dict), "generate requires a JSON request file")
        design = request.get("design")
        require(isinstance(design, dict), "generate request requires a design object")
        if run_id:
            require(not data and not preparation, "An existing run already has data and preparation snapshots")
            folder, manifest = store.state(run_id)
            require(not manifest.get("interactive"), "Use the checkpoint workflow for an interactive run")
            require(manifest["head"] == 0, "First chart already exists; use context to retrieve it")
            if "brief" in request:
                require(_brief_identity(request["brief"]) == _brief_identity(read(folder / "brief.json")),
                        "The brief has changed; create a new run to change the input")
        else:
            require(data and "brief" in request, "A new chart requires --data and a brief object")
            run = store.init(data, request["brief"], max_revisions, preparation, require_abstraction=True)
            run_id = run["run_id"]
            folder = Path(run["folder"])

        stage = "abstraction"
        if "abstraction" in request:
            store.save_abstraction(run_id, request["abstraction"])
        _, manifest = store.state(run_id)
        require(manifest.get("abstraction_digest"),
                "Provide a structured abstraction or save one for this run before generating the chart")
        store.abstraction(folder, manifest, ready=True)
        if "case_task" in request:
            stage = "retrieve"
            store.retrieve(run_id, request["case_task"], rag_root, library)
        stage = "design"
        store.design(run_id, design, 0)
        stage = "render"
        record = render_design(store, run_id, 0, renderer=renderer)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        raise GenerationError(stage, run_id, error) from error

    bundle = Path(record["bundle"])
    return {
        "run_id": run_id,
        "revision": record["revision"],
        "row_count": record["row_count"],
        "artifact_digest": record["artifact_digest"],
        "status": "awaiting_review",
        "artifacts": {name: str(bundle / name) for name in ("index.html", "chart.svg", "preview.png", "render.mjs")},
        "design_path": str(bundle.parent / "design.json"),
        "abstraction_path": str(bundle.parent / "abstraction.json"),
        "analysis_brief_path": str(folder / "brief.json"),
        "data_path": str(folder / "data.json"),
        "structural_checks_path": str(bundle.parent / "rules.json"),
    }
