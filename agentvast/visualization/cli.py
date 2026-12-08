"""Portable Claude skill tools. JSON files carry requests, never shell interpolation."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

from .workflow import Workflow, read
from .generate import GenerationError


def main(argv=None):
    parser = argparse.ArgumentParser(description="Design-first single-chart workflow; no implicit model calls")
    parser.add_argument("action", choices=[
        "doctor", "init", "abstraction", "generate", "status", "context", "retrieve", "design", "render", "commit",
        "review", "patch-plan", "restore", "finish", "checkpoint.present", "checkpoint.respond",
        "checkpoint.status", "pipeline.start", "conversation.context", "conversation.reply",
        "conversation.thread", "conversation.remember", "review.status", "review.wait",
        "review.receive", "review.resolve",
    ])
    parser.add_argument("--project", default=str(Path.cwd()))
    parser.add_argument("--run")
    parser.add_argument("--file", help="JSON request file")
    parser.add_argument("--data", help="Flat CSV/JSON data view; prepare large/nested raw data separately")
    parser.add_argument("--preparation", help="Optional Python data-preparation source to preserve")
    parser.add_argument("--bundle", help="Rendered chart.svg, preview.png, index.html and render.mjs directory")
    parser.add_argument("--renderer", help="Optional local .mjs renderer for generate or render")
    parser.add_argument("--feedback", help="JSON containing natural-language request")
    parser.add_argument("--base", type=int)
    parser.add_argument("--revision", type=int)
    parser.add_argument("--max-revisions", type=int, default=3)
    parser.add_argument("--rag-root")
    parser.add_argument("--library")
    parser.add_argument("--output")
    parser.add_argument("--interactive", action="store_true")
    parser.add_argument("--require-abstraction", action="store_true",
                        help="Bind a new init run to the structured task/data abstraction workflow")
    parser.add_argument("--checkpoint", choices=["problem", "abstraction", "encoding", "prototype"])
    parser.add_argument("--state-version", type=int)
    parser.add_argument("--presentation-digest")
    parser.add_argument("--message-id")
    parser.add_argument("--feedback-id")
    parser.add_argument("--timeout", type=float, default=0)
    args = parser.parse_args(argv)
    if args.renderer and args.action not in {"generate", "render"}:
        parser.error("--renderer is supported by generate and render")
    if args.require_abstraction and args.action != "init":
        parser.error("--require-abstraction is supported by init; generate already enforces it")
    try:
        store = Workflow(args.project)
        payload = read(args.file) if args.file else None
        if args.action == "doctor":
            from .render import renderer_info
            result = renderer_info()
        elif args.action == "init":
            if not args.data or payload is None:
                raise ValueError("init requires --data and --file BRIEF.json")
            result = store.init(args.data, payload, args.max_revisions, args.preparation, args.interactive,
                                require_abstraction=args.require_abstraction)
        elif args.action == "generate":
            from .generate import generate_chart
            if args.interactive:
                raise ValueError("generate creates the first chart directly; use init --interactive for checkpoints")
            if args.base is not None or args.revision is not None or args.feedback or args.bundle:
                raise ValueError("generate creates the first revision; use design and render or commit for revisions")
            result = generate_chart(
                store, payload, data=args.data, preparation=args.preparation, run_id=args.run,
                renderer=args.renderer, max_revisions=args.max_revisions, rag_root=args.rag_root, library=args.library,
            )
        else:
            store.folder(args.run)
            if args.action == "pipeline.start":
                import urllib.request
                base = 'http://127.0.0.1:8767/api/visual-conversation'
                with urllib.request.urlopen(base+'/runs',timeout=10) as response:
                    info=json.load(response)
                if Path(info['project']).resolve()!=store.project:
                    raise ValueError('设计审阅服务属于另一项目，请保留任务并切换正确的项目服务')
                request=urllib.request.Request(base+f'/runs/{args.run}/pipeline/start',data=b'{}',headers={'Content-Type':'application/json'},method='POST')
                with urllib.request.urlopen(request,timeout=15) as response:
                    result=json.load(response)
                result['review_url']='http://127.0.0.1:3000/?page=studio&run='+args.run
            elif args.action.startswith("review."):
                from . import review_panel as panel
                if args.action == "review.status":
                    result = panel.snapshot(store, args.run)
                elif args.action == "review.wait":
                    result = panel.inbox(store, args.run, args.timeout)
                elif args.action == "review.receive":
                    result = panel.receive(store, args.run, args.feedback_id)
                else:
                    result = panel.resolve(store, args.run, args.feedback_id, payload)
            elif args.action.startswith("conversation."):
                from . import conversation as chat
                if args.action=="conversation.thread":
                    result=chat.thread(store,args.run)
                elif args.action=="conversation.context":
                    result=chat.context_for(store,args.run,args.message_id)
                elif args.action=="conversation.remember":
                    result=chat.remember(store,args.run,payload or {})
                else:
                    result=chat.reply(store,args.run,args.message_id,(payload or {}).get("content"))
            elif args.action.startswith("checkpoint."):
                from . import checkpoints
                if args.action == "checkpoint.status":
                    result = checkpoints.status(store, args.run)
                else:
                    if args.state_version is None or payload is None or not args.checkpoint:
                        raise ValueError("Specify --checkpoint, --state-version and --file")
                    if args.action == "checkpoint.present":
                        result = checkpoints.present(store, args.run, args.checkpoint, payload, args.state_version)
                    else:
                        result = checkpoints.respond(store, args.run, args.checkpoint, payload, args.state_version, args.presentation_digest)
            elif args.action == "status":
                folder, manifest = store.state(args.run)
                result = dict(manifest, folder=str(folder))
                if manifest["head"]:
                    _, _, record = store.version(args.run)
                    result["current_version"] = record
            elif args.action == "context":
                from .main_context import pack
                result = pack(store, args.run)
            elif args.action == "abstraction":
                if payload is None:
                    raise ValueError("abstraction requires --file ABSTRACTION.json")
                result = store.save_abstraction(args.run, payload)
            elif args.action == "retrieve":
                if payload is None:
                    raise ValueError("retrieve requires --file TASK_PROFILE.json")
                result = store.retrieve(args.run, payload, args.rag_root, args.library)
            elif args.action == "design":
                if payload is None or args.base is None:
                    raise ValueError("design requires --file DESIGN.json and explicit --base")
                result = store.design(args.run, payload, args.base)
            elif args.action == "commit":
                if not args.bundle or args.base is None:
                    raise ValueError("commit requires --bundle and explicit --base")
                result = store.commit(args.run, args.bundle, args.base, read(args.feedback) if args.feedback else None)
            elif args.action == "render":
                from .render import render_design
                if args.base is None:
                    raise ValueError("render requires explicit --base")
                result = render_design(
                    store, args.run, args.base, renderer=args.renderer,
                    feedback=read(args.feedback) if args.feedback else None,
                )
            else:
                if args.revision is None:
                    raise ValueError("Specify --revision explicitly")
                if args.action == "restore":
                    if args.base is None:
                        raise ValueError("restore requires explicit --base for current head")
                    result = store.restore(args.run, args.revision, args.base)
                elif args.action == "review":
                    if payload is None:
                        raise ValueError("review requires --file REVIEW.json")
                    result = store.evaluate(args.run, payload, args.revision)
                elif args.action == "patch-plan":
                    result = store.patch_plan(args.run, args.revision)
                else:
                    result = store.finish(args.run, args.revision)
        if args.action in {"init", "generate", "render", "commit", "review", "restore", "finish"}:
            result["continuation"] = {
                "action": "context", "project": str(store.project),
                "run_id": result.get("run_id", args.run),
            }
        if args.output:
            from .workflow import write
            write(args.output, result)
        print(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2))
        return 0
    except GenerationError as error:
        print(json.dumps({"error": str(error), "stage": error.stage, "run_id": error.run_id},
                         ensure_ascii=False), file=sys.stderr)
        return 1
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
