"""Run a local D3 renderer against a frozen view and save its artifacts."""

import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from .checkpoints import approved
from .workflow import inspect_svg, read, require, sha, write


def renderer_info():
    repo = Path(__file__).resolve().parents[2]
    modules = repo / "frontend/node_modules"
    fallback = Path.home() / ".cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node"
    node = os.environ.get("AGENTVAST_NODE") or (str(fallback) if fallback.is_file() else shutil.which("node"))
    starter = Path(__file__).parent / "assets/render-starter.mjs"
    return {
        "node": node,
        "modules": str(modules),
        "external_model_calls": False,
        "render_starter": str(starter),
        "ready": bool(node and starter.is_file() and (modules / "d3-scale").is_dir() and (modules / "sharp").is_dir()),
    }


def render_starter(store, run_id, base, feedback=None):
    return render_design(store, run_id, base, feedback=feedback)


def render_design(store, run_id, base, *, feedback=None, renderer=None):
    runtime = renderer_info()
    require(runtime["ready"], "Install the frontend rendering dependencies or set AGENTVAST_NODE")
    source = Path(renderer or runtime["render_starter"]).expanduser().resolve()
    require(source.suffix == ".mjs" and source.is_file(), "Renderer must be an existing .mjs file")
    with TemporaryDirectory(prefix="agentvast-render-") as temp:
        working = Path(temp)
        with store.locked(run_id):
            folder, manifest = store.state(run_id)
            require(base == manifest["head"], "Stale base revision")
            approved(folder, manifest, ("problem", "abstraction", "encoding"))
            pending = read(folder / "design.json")
            require(base == pending["base"], "Refresh design against current head")
            store.check_design_abstraction(folder, manifest, pending)
            if renderer is None:
                selected = next(choice for choice in pending["spec"]["candidates"]
                                if choice["id"] == pending["spec"]["selected_candidate"])
                require(selected.get("renderer") == "point-comparison-starter",
                        "Select a candidate marked renderer=point-comparison-starter or pass --renderer")
            for name in ("data.json", "brief.json"):
                shutil.copyfile(folder / name, working / name)
                require(sha(working / name) == manifest["snapshots"][name], f"Snapshot changed: {name}")
            write(working / "design.json", pending)

        bundle = working / "bundle"
        bundle.mkdir()
        staged_source = working / "render.mjs"
        shutil.copyfile(source, staged_source)
        source_digest = sha(staged_source)
        result = subprocess.run(
            [runtime["node"], str(staged_source), str(working), str(bundle), runtime["modules"]],
            cwd=working, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
        )
        require(result.returncode == 0, "D3 render failed: " + (result.stderr or result.stdout)[-1500:])
        require(bundle.is_dir() and not bundle.is_symlink(), "Renderer must write a local bundle directory")
        require(sha(staged_source) == source_digest, "Renderer source changed during execution")
        archived_source = bundle / "render.mjs"
        require(not archived_source.is_symlink(), "Renderer source cannot be a symlink")
        if archived_source.exists():
            require(archived_source.is_file() and sha(archived_source) == source_digest,
                    "Bundle renderer does not match the executed source")
        else:
            shutil.copyfile(staged_source, archived_source)
        for name in ("data.json", "brief.json"):
            require(sha(working / name) == manifest["snapshots"][name], f"Renderer modified its input: {name}")
        require(read(working / "design.json") == pending, "Renderer modified its design input")
        rows = read(working / "data.json")
        if renderer is not None:
            svg = bundle / "chart.svg"
            preview = bundle / "preview.png"
            require(svg.is_file() and not svg.is_symlink(), "Renderer must write an SVG file")
            require(not preview.is_symlink() and (not preview.exists() or preview.is_file()),
                    "PNG output must be a local file")
            inspect_svg(svg, [row["__row_id"] for row in rows])
            rasterize = Path(__file__).parent / "assets/render-preview.mjs"
            result = subprocess.run(
                [runtime["node"], str(rasterize), str(svg), str(preview), runtime["modules"]],
                cwd=working, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
            )
            require(result.returncode == 0, "SVG preview failed: " + (result.stderr or result.stdout)[-1500:])
        record = store.commit(run_id, bundle, base, feedback, expected_design=pending)
        return {**record, "row_count": len(rows)}
