"""Local artifacts and honest review gates; no hidden model calls or code execution."""
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import uuid
import xml.etree.ElementTree as ET
from contextlib import contextmanager
from datetime import datetime, timezone

from agentvast.charting.data import parse_dataset, MAX_BYTES

DIMENSIONS = ("data_correctness", "analytic_clarity", "readability", "visual_hierarchy",
              "annotation_quality", "interaction")


def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2), encoding="utf-8")
    os.replace(str(temp), str(path))


def require(value, message):
    if not value:
        raise ValueError(message)


def text(value):
    return isinstance(value, str) and bool(value.strip())


def validate_brief(brief):
    require(isinstance(brief, dict), "brief must be an object")
    for key in ("subtask_id", "question", "finding", "data_preparation"):
        require(text(brief.get(key)), "brief requires " + key)
    require(brief.get("finding_status") in {"supported", "hypothesis", "exploration"},
            "finding_status must be supported, hypothesis or exploration")
    require(isinstance(brief.get("limitations"), list), "brief requires limitations list")
    require(isinstance(brief.get("evidence"), list), "brief requires evidence list")
    if brief["finding_status"] == "supported":
        require(brief["evidence"], "supported findings require source evidence")
    for evidence in brief["evidence"]:
        require(isinstance(evidence, dict) and text(evidence.get("path")) and text(evidence.get("locator")),
                "evidence requires a local path and record/field locator")


def validate_design(design, fields, candidates):
    require(isinstance(design, dict), "design must be an object")
    for key in ("task_abstraction", "data_abstraction", "visual_goal", "layout", "expected_focal_point"):
        require(text(design.get(key)), "design requires a non-empty string: " + key)
    options = design.get("candidates", [])
    require(isinstance(options, list) and len(options) >= 2, "compare at least two candidate designs (three recommended)")
    ids = []
    for option in options:
        require(isinstance(option, dict), "candidate must be an object")
        for key in ("id", "chart_family", "rationale", "risk"):
            require(text(option.get(key)), "candidate requires " + key)
        ids.append(option["id"])
    require(len(set(ids)) == len(ids) and design.get("selected_candidate") in ids,
            "selected_candidate must name a unique candidate")
    encodings = design.get("encodings")
    require(isinstance(encodings, dict) and encodings, "design requires explicit encodings")
    for channel, encoding in encodings.items():
        require(isinstance(encoding, dict) and text(encoding.get("meaning")), "encoding requires meaning: " + channel)
        if "field" in encoding:
            require(encoding["field"] in fields, "encoding uses unknown field: " + str(encoding["field"]))
        require("field" in encoding or "constant" in encoding, "encoding requires field or constant")
    for key in ("transformations", "annotations", "interactions", "preserve"):
        require(isinstance(design.get(key), list), "design requires list: " + key)
    require(isinstance(design.get("style"), dict) and design["style"], "design requires style tokens")
    grounding = design.get("case_grounding")
    require(isinstance(grounding, list), "design requires case_grounding list")
    known = {c["view"]["view_id"]: c["view"] for c in candidates}
    for entry in grounding:
        require(isinstance(entry, dict) and entry.get("view_id") in known, "unknown retrieved view_id")
        require(text(entry.get("adaptation")), "case grounding requires adaptation rationale")
        refs = entry.get("evidence_indices")
        require(isinstance(refs, list) and refs, "case grounding requires evidence_indices")
        require(all(type(i) is int and 0 <= i < len(known[entry["view_id"]]["evidence"]) for i in refs),
                "unknown case evidence index")
    if not grounding:
        require(text(design.get("no_case_reason")), "explain why no retrieved case is reused")


def inspect_svg(path, row_ids):
    """Structural checks only; these do not certify semantics, overlap or perception."""
    raw = Path(path).read_text(encoding="utf-8")
    require("<!DOCTYPE" not in raw.upper() and "<!ENTITY" not in raw.upper(), "SVG entities are unsupported")
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as error:
        raise ValueError("Invalid SVG XML: " + str(error))
    require(root.tag.rsplit("}", 1)[-1] == "svg", "chart.svg must have an SVG root")
    view = [float(v) for v in re.split(r"[ ,]+", root.attrib.get("viewBox", "").strip()) if v]
    require(len(view) == 4 and all(math.isfinite(v) for v in view) and view[2] > 0 and view[3] > 0,
            "SVG requires a finite, positive viewBox")
    ids, bound, marks = [], [], 0
    for node in root.iter():
        tag = node.tag.rsplit("}", 1)[-1]
        if "id" in node.attrib:
            ids.append(node.attrib["id"])
        if "data-row-id" in node.attrib:
            bound.append(node.attrib["data-row-id"])
        marks += tag in {"circle", "rect", "line", "path", "polygon", "ellipse"}
    require(ids and len(set(ids)) == len(ids), "SVG needs unique stable element IDs")
    require(marks and bound, "SVG needs graphic marks bound with data-row-id")
    require(set(bound) <= set(row_ids), "SVG refers to rows outside the versioned dataset")
    return {"passed": True, "scope": "XML, viewBox, stable IDs and row-reference membership only",
            "graphic_count": marks, "bound_rows": len(set(bound)), "dataset_rows": len(row_ids),
            "requires_visual_review": ["clipping", "label_overlap", "readability", "visual_hierarchy"],
            "requires_analytic_review": ["encoding_correctness", "claim_support", "aggregation", "context"]}


def validate_review(report):
    require(isinstance(report, dict), "review must be an object")
    require(text(report.get("reviewer")) and report.get("method") in {"current_agent_visual_review", "human_review", "external_model"}, "identify reviewer and actual review method")
    require(isinstance(report.get("checks"), dict), "review requires explicit checks")
    for name in ("data_verified", "render_inspected", "interactions_tested"):
        require(type(report["checks"].get(name)) is bool, "review check must be boolean: " + name)
    for name in DIMENSIONS:
        item = report.get("dimensions", {}).get(name, {})
        score = item.get("score")
        require(type(score) in (int, float) and math.isfinite(score) and 0 <= score <= 1,
                "score must be finite and between 0 and 1: " + name)
        require(text(item.get("evidence")), "dimension needs observable evidence: " + name)
    require(report.get("verdict") in {"revise", "ready", "blocked"}, "review verdict must be revise, ready or blocked")
    require(isinstance(report.get("issues"), list), "review requires issues list")
    for issue in report["issues"]:
        require(issue.get("severity") in {"high", "medium", "low"} and text(issue.get("target"))
                and text(issue.get("message")) and text(issue.get("fix")), "issues need severity, target, message and actionable fix")


class Workflow:
    def __init__(self, project):
        self.project = Path(project).expanduser().resolve()
        self.root = self.project / ".agentvast" / "visualizations"

    def folder(self, run_id):
        require(isinstance(run_id, str) and re.fullmatch(r"vis_[a-f0-9]{12}", run_id), "invalid run ID")
        path = self.root / run_id
        require(path.is_dir(), "unknown run ID")
        return path

    @contextmanager
    def locked(self, run_id):
        folder = self.folder(run_id)
        lock = folder / ".write-lock"
        try:
            fd = os.open(str(lock), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            raise ValueError("Another writer holds this workflow; after a crash verify no writer is running before removing .write-lock")
        try:
            os.write(fd, str(os.getpid()).encode())
            yield folder
        finally:
            os.close(fd)
            lock.unlink()

    def state(self, run_id):
        folder = self.folder(run_id)
        manifest = read(folder / "manifest.json")
        for filename, digest in manifest["snapshots"].items():
            require(sha(folder / filename) == digest, "Snapshot changed: " + filename)
        return folder, manifest

    def init(self, data, brief, rounds=3, preparation=None, interactive=False, require_abstraction=False):
        validate_brief(brief)
        require(type(rounds) is int and 1 <= rounds <= 6, "max revisions must be 1–6")
        data = Path(data).expanduser().resolve()
        require(data.stat().st_size <= MAX_BYTES, "Prepare a flat data view under 8 MB before generation")
        rows, profile = parse_dataset(data.name, data.read_text(encoding="utf-8-sig"))
        evidence = []
        for item in brief["evidence"]:
            path = Path(item["path"]).expanduser().resolve()
            require(path.is_file(), "Evidence source does not exist: " + str(path))
            evidence.append(dict(item, path=str(path), sha256=sha(path)))
        run_id = "vis_" + uuid.uuid4().hex[:12]
        folder = self.root / run_id
        folder.mkdir(parents=True)
        write(folder / "brief.json", dict(brief, evidence=evidence))
        write(folder / "data.json", rows)
        write(folder / "profile.json", profile)
        shutil.copyfile(str(data), str(folder / ("input" + data.suffix.lower())))
        if preparation:
            shutil.copyfile(str(preparation), str(folder / "prepare.py"))
        snapshots = {p.name: sha(p) for p in folder.iterdir() if p.is_file()}
        manifest = {"schema": "visual-workflow/1", "run_id": run_id, "head": 0, "status": "framed",
                    "max_revisions": rounds, "source": {"path": str(data), "sha256": sha(data)},
                    "snapshots": snapshots, "created_at": datetime.now(timezone.utc).isoformat(),
                    "external_model_calls": False, "interactive": bool(interactive)}
        if require_abstraction:
            manifest["abstraction_required"] = True
        write(folder / "manifest.json", manifest)
        return dict(manifest, folder=str(folder), profile=profile)

    def save_abstraction(self, run_id, value):
        from .abstraction import validate_abstraction

        with self.locked(run_id) as folder:
            _, manifest = self.state(run_id)
            readiness = validate_abstraction(value, read(folder / "profile.json"), read(folder / "data.json"))
            document = {
                "schema": "visual-task-data-abstraction/1",
                "data_digest": manifest["snapshots"]["data.json"],
                "brief_digest": manifest["snapshots"]["brief.json"],
                "task": value["task"], "data": value["data"], "readiness": readiness,
            }
            canonical = json.dumps(document, ensure_ascii=False, sort_keys=True, allow_nan=False, indent=2)
            digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
            path = folder / "abstractions" / (digest + ".json")
            if not path.exists():
                write(path, json.loads(canonical))
            require(sha(path) == digest, "Saved abstraction changed")
            if manifest.get("abstraction_digest") != digest:
                manifest.pop("final_revision", None)
                manifest["status"] = ("abstraction_blocked" if not readiness["ready"] else
                                      "abstraction_changed" if manifest["head"] else "abstracted")
            manifest.update(abstraction_required=True, abstraction_digest=digest)
            write(folder / "manifest.json", manifest)
        return {"run_id": run_id, "digest": digest, "path": str(path), "readiness": readiness}

    def abstraction(self, folder, manifest, *, ready=False):
        digest = manifest.get("abstraction_digest")
        if not digest:
            require(not (ready and manifest.get("abstraction_required")),
                    "Task/data abstraction is required before design; run abstraction --run RUN --file FILE")
            return None
        require(re.fullmatch(r"[a-f0-9]{64}", digest), "Invalid abstraction digest")
        path = folder / "abstractions" / (digest + ".json")
        require(sha(path) == digest, "Saved abstraction changed")
        document = read(path)
        require(document["data_digest"] == manifest["snapshots"]["data.json"]
                and document["brief_digest"] == manifest["snapshots"]["brief.json"],
                "Abstraction does not match the current task or data snapshot")
        if ready and not document["readiness"]["ready"]:
            primary = document["readiness"]["primary_task"]
            missing = "; ".join(document["readiness"]["blocked_tasks"][primary])
            raise ValueError(f"Primary task {primary} is blocked: {missing}")
        return {"digest": digest, "path": str(path), **document}

    def retrieve(self, run_id, task, root=None, library=None):
        from agentvast.design_cases import pipeline
        from agentvast.design_cases.cli import locations
        root, library = locations(root, library)
        require(isinstance(task, dict), "retrieval task must be an object")
        require(isinstance(task.get("queries"), list) and task["queries"], "retrieval task requires English queries")
        require(isinstance(task.get("exclude_challenge_groups"), list), "set explicit challenge exclusions (may be empty outside evaluation)")
        with self.locked(run_id) as folder:
            _, manifest = self.state(run_id)
            self.abstraction(folder, manifest, ready=True)
            result = pipeline.retrieve(root, task, 5)
            pipeline.verify_evidence(result, library)
            result["source_library"] = str(library)
            result["external_model_calls"] = False
            write(folder / "retrieval.json", result)
        return result

    def design(self, run_id, design, base):
        with self.locked(run_id) as folder:
            _, manifest = self.state(run_id)
            require(base == manifest["head"], "Stale base revision; inspect current head before editing")
            abstraction = self.abstraction(folder, manifest, ready=True)
            from .checkpoints import approved
            approved(folder, manifest, ("problem", "abstraction"))
            profile = read(folder / "profile.json")
            retrieval = read(folder / "retrieval.json") if (folder / "retrieval.json").exists() else {"candidates": []}
            if retrieval.get("candidates"):
                from agentvast.design_cases.pipeline import verify_evidence
                verify_evidence(retrieval, Path(retrieval["source_library"]))
            validate_design(design, {f["name"] for f in profile["fields"]}, retrieval["candidates"])
            pending = {"base": base, "spec": design}
            if abstraction:
                from .abstraction import validate_design_support
                validate_design_support(design, abstraction)
                pending["abstraction_digest"] = abstraction["digest"]
            write(folder / "design.json", pending)
        return {"valid": True, "scope": "contract, fields and case reference membership; not design quality"}

    def check_design_abstraction(self, folder, manifest, pending):
        abstraction = self.abstraction(folder, manifest, ready=True)
        if abstraction:
            require(pending.get("abstraction_digest") == abstraction["digest"],
                    "Task/data abstraction changed; update the design against the current abstraction")
        return abstraction

    def commit(self, run_id, bundle, base, feedback=None, *, expected_design=None):
        with self.locked(run_id) as folder:
            _, manifest = self.state(run_id)
            require(base == manifest["head"], "Stale base revision; no artifacts were overwritten")
            from .checkpoints import approved
            approved(folder, manifest, ("problem", "abstraction", "encoding"))
            versions = folder / "versions"
            versions.mkdir(exist_ok=True)
            numbers = [int(p.name) for p in versions.iterdir() if p.name.isdigit()]
            number = max(numbers or [0]) + 1
            require(number <= manifest["max_revisions"], "Revision budget exhausted; keep the best version and report unresolved issues")
            pending = read(folder / "design.json")
            require(pending["base"] == base, "Refresh design against current head")
            abstraction = self.check_design_abstraction(folder, manifest, pending)
            if expected_design is not None:
                require(pending == expected_design, "Design changed during rendering; render the current design again")
            if base:
                require(isinstance(feedback, dict) and text(feedback.get("request")), "Revisions require natural-language feedback in a JSON request field")
            bundle = Path(bundle).resolve()
            require(bundle.is_dir(), "bundle must be a directory")
            require(not any(p.is_symlink() for p in bundle.rglob("*")), "Bundle must contain actual files, not symlinks")
            for name in ("chart.svg", "preview.png", "index.html", "render.mjs"):
                require((bundle / name).is_file(), "Missing rendered bundle file: " + name)
            require((bundle / "preview.png").read_bytes().startswith(b"\x89PNG\r\n\x1a\n"), "preview.png is not PNG")
            checks = inspect_svg(bundle / "chart.svg", [r["__row_id"] for r in read(folder / "data.json")])
            stage = folder / (".stage-" + uuid.uuid4().hex)
            try:
                stage.mkdir()
                shutil.copytree(str(bundle), str(stage / "bundle"))
                write(stage / "design.json", pending["spec"])
                if abstraction:
                    shutil.copyfile(abstraction["path"], str(stage / "abstraction.json"))
                write(stage / "feedback.json", feedback or {"request": "Initial design"})
                write(stage / "rules.json", checks)
                if (folder / "retrieval.json").is_file():
                    shutil.copyfile(str(folder / "retrieval.json"), str(stage / "retrieval.json"))
                assets = {str(p.relative_to(stage)): sha(p) for p in stage.rglob("*") if p.is_file()}
                signature = hashlib.sha256(json.dumps(assets, sort_keys=True).encode()).hexdigest()
                record = {"revision": number, "parent": base, "files": assets, "artifact_digest": signature,
                          "data_digest": manifest["snapshots"]["data.json"], "review": None}
                write(stage / "record.json", record)
                os.replace(str(stage), str(versions / str(number)))
            finally:
                if stage.exists():
                    shutil.rmtree(str(stage))
            manifest.update(head=number, status="awaiting_review")
            manifest.pop("final_revision", None)
            write(folder / "manifest.json", manifest)
        return dict(record, bundle=str(versions / str(number) / "bundle"))

    def version(self, run_id, revision=None):
        folder, manifest = self.state(run_id)
        revision = manifest["head"] if revision is None else revision
        require(type(revision) is int and revision > 0, "No rendered revision exists")
        version = folder / "versions" / str(revision)
        record = read(version / "record.json")
        for name, digest in record["files"].items():
            require(sha(version / name) == digest, "Version artifact changed: " + name)
        return folder, version, record

    def evaluate(self, run_id, report, revision):
        with self.locked(run_id) as folder:
            _, version, record = self.version(run_id, revision)
            require(report.get("artifact_digest") == record["artifact_digest"], "Review belongs to another rendered artifact")
            validate_review(report)
            reviews = folder / "reviews"
            reviews.mkdir(exist_ok=True)
            review_id = "r{}_{}.json".format(revision, uuid.uuid4().hex[:8])
            write(reviews / review_id, dict(report, scores_are="uncalibrated reviewer judgments; not quality certification"))
            record["review"] = review_id
            record["review_sha256"] = sha(reviews / review_id)
            write(version / "record.json", record)
            manifest = read(folder / "manifest.json")
            if manifest["head"] == revision:
                manifest.update(status="reviewed")
                manifest.pop("final_revision", None)
                write(folder / "manifest.json", manifest)
        return {"review": review_id, "verdict": report["verdict"]}

    def reviewed(self, run_id, revision):
        folder, version, record = self.version(run_id, revision)
        require(record.get("review"), "Rendered revision has not been reviewed")
        path = folder / "reviews" / record["review"]
        require(sha(path) == record["review_sha256"], "Saved review changed")
        return version, record, read(path)

    def patch_plan(self, run_id, revision):
        version, _, report = self.reviewed(run_id, revision)
        return {"base_revision": revision, "must_fix": [i for i in report["issues"] if i["severity"] == "high"],
                "should_fix": [i for i in report["issues"] if i["severity"] != "high"],
                "do_not_change": read(version / "design.json")["preserve"],
                "routing": "Return to design selection if encoding cannot serve the task; otherwise patch named elements only"}

    def restore(self, run_id, revision, base):
        _, version, record = self.version(run_id, revision)
        with self.locked(run_id) as folder:
            _, manifest = self.state(run_id)
            require(base == manifest["head"], "Stale base revision")
            abstraction = self.abstraction(folder, manifest, ready=True)
            pending = {"base": base, "spec": read(version / "design.json")}
            if abstraction:
                require(record["files"].get("abstraction.json") == abstraction["digest"],
                        "This revision has a different abstraction; restore that abstraction before restoring the chart")
                pending["abstraction_digest"] = abstraction["digest"]
            old = version / "retrieval.json"
            if old.is_file():
                shutil.copyfile(str(old), str(folder / "retrieval.json"))
            elif (folder / "retrieval.json").exists():
                (folder / "retrieval.json").unlink()
            write(folder / "design.json", pending)
        return self.commit(run_id, version / "bundle", base,
                           {"request": "Restore rendered design from revision {}; retain all history and review the new version.".format(revision),
                            "restored_from_revision": revision}, expected_design=pending)

    def finish(self, run_id, revision):
        with self.locked(run_id) as folder:
            version, record, report = self.reviewed(run_id, revision)
            require(report["verdict"] == "ready" and all(report["checks"].values())
                    and not any(i["severity"] == "high" for i in report["issues"]),
                    "Cannot finalize: resolve hard failures and complete actual data, visual and interaction review")
            manifest = read(folder / "manifest.json")
            require(revision == manifest["head"], "Finalization requires current head")
            abstraction = self.abstraction(folder, manifest, ready=True)
            if abstraction:
                require(record["files"].get("abstraction.json") == abstraction["digest"],
                        "Render and review the current task/data abstraction before finalizing")
            from .checkpoints import approved
            approved(folder, manifest, ("problem", "abstraction", "encoding", "prototype"), record)
            if manifest.get("interactive"):
                from .checkpoints import spec_digest
                require(spec_digest(read(version / "design.json")) == spec_digest(read(folder / "design.json")["spec"]),
                        "Rendered design differs from the approved current design; render and review a new version")
            manifest.update(status="complete", final_revision=revision)
            write(folder / "manifest.json", manifest)
        return {"revision": revision, "bundle": str(version / "bundle"), "artifact_digest": record["artifact_digest"],
                "review": report, "note": "Current reviewer accepted this version; scores are not independent validation"}
