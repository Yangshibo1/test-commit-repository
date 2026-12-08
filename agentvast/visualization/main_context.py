"""Give the originating agent the saved context for a chart and all its revisions."""

from . import checkpoints, review_panel
from .workflow import read


def describe_revision(version, record, design, parent, reviews):
    files = record["files"]
    prior_files, prior_design = parent
    changed_files = sorted(
        name[len("bundle/"):]
        for name in files.keys() | prior_files.keys()
        if name.startswith("bundle/") and files.get(name) != prior_files.get(name)
    )
    changed_design = sorted(
        key for key in design.keys() | prior_design.keys()
        if key not in design or key not in prior_design or design[key] != prior_design[key]
    )
    return {
        "revision": record["revision"], "parent": record["parent"],
        "artifact_digest": record["artifact_digest"],
        "feedback": read(version / "feedback.json"),
        "changed_design_sections": changed_design,
        "changed_bundle_files": changed_files,
        "design_path": str(version / "design.json"),
        "abstraction_path": str(version / "abstraction.json") if "abstraction.json" in files else None,
        "case_retrieval_path": str(version / "retrieval.json") if "retrieval.json" in files else None,
        "artifacts": {
            name[len("bundle/"):]: str(version / name)
            for name in files if name.startswith("bundle/")
        },
        "structural_checks": read(version / "rules.json"),
        "reviews": reviews,
        "latest_review_id": record["review"],
    }


def pack(store, run_id):
    """Read a coherent view of the existing journals, with paths to large inputs."""
    with store.locked(run_id):
        folder, manifest = store.state(run_id)
        review_reports = {}
        for path in sorted((folder / "reviews").glob("*.json")):
            report = read(path)
            review_reports.setdefault(report["artifact_digest"], []).append({
                "id": path.name, "path": str(path), "report": report,
            })
        history = []
        versions = {0: ({}, {})}
        # Only include the committed lineage. An interrupted write can leave an
        # unreferenced version directory before the manifest advances.
        lineage = []
        revision = manifest["head"]
        while revision:
            _, path, record = store.version(run_id, revision)
            lineage.append((path, record))
            revision = record["parent"]
        for path, record in reversed(lineage):
            spec = read(path / "design.json")
            if record["review"]:
                store.reviewed(run_id, record["revision"])
            reports = [
                report for report in review_reports.get(record["artifact_digest"], [])
                if report["id"].startswith(f"r{record['revision']}_")
            ]
            history.append(describe_revision(path, record, spec, versions[record["parent"]], reports))
            versions[record["revision"]] = (record["files"], spec)

        point = folder / "design.json"
        draft = read(point) if point.exists() else None
        feedback = [
            {
                **{k: v for k, v in record.items() if k != "context"},
                "context_path": str(folder / "review-panel" / "feedback" / (record["id"] + ".json")),
            }
            for record in review_panel.records(folder)
        ]
        return {
            "schema": "visual-workflow-main-context/1",
            "run_id": run_id,
            "project": str(store.project),
            "status": manifest["status"],
            "head_revision": manifest["head"],
            "final_revision": manifest.get("final_revision"),
            "max_revisions": manifest["max_revisions"],
            "brief": read(folder / "brief.json"),
            "abstraction": store.abstraction(folder, manifest),
            "inputs": {
                name: {"path": str(folder / name), "sha256": digest}
                for name, digest in manifest["snapshots"].items()
            },
            "current_design": versions[manifest["head"]][1] or None,
            "working_design": draft,
            "case_retrieval_path": str(folder / "retrieval.json") if (folder / "retrieval.json").is_file() else None,
            "revisions": history,
            "checkpoints": checkpoints.status(store, run_id) if manifest.get("interactive") else None,
            "checkpoint_history_path": str(folder / "interactions") if (folder / "interactions").is_dir() else None,
            "presentations_path": str(folder / "presentations") if (folder / "presentations").is_dir() else None,
            "web_review_feedback": feedback,
            "conversation_path": str(folder / "conversation") if (folder / "conversation").is_dir() else None,
        }
