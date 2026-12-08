"""Deterministic Dataset-to-Chart tools, usable from an agent's normal shell."""

import argparse
import json
import os
from pathlib import Path
import sys
from agentvast.charting.data import ChartError, MAX_BYTES
from agentvast.charting.store import ChartStore


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Dataset → Vega-Lite 图表工具；输入文件使用 JSON，避免在 shell 中拼接长文本"
    )
    parser.add_argument(
        "--project", default=os.environ.get("AGENTVAST_PROJECT_ROOT", str(Path.cwd()))
    )
    parser.add_argument("--root", help="Optional independent chart store path")
    parser.add_argument(
        "action",
        choices=[
            "dataset.register",
            "dataset.inspect",
            "chart.template",
            "chart.create",
            "chart.validate",
            "chart.get",
            "chart.patch",
            "chart.preview",
            "chart.publish",
        ],
    )
    parser.add_argument("--file", help="CSV/JSON dataset path")
    parser.add_argument("--dataset")
    parser.add_argument("--chart")
    parser.add_argument("--revision", type=int)
    parser.add_argument("--payload-file", help="UTF-8 JSON request file")
    args = parser.parse_args(argv)
    try:
        store = ChartStore(args.project, args.root)
        payload = (
            json.loads(Path(args.payload_file).read_text(encoding="utf-8"))
            if args.payload_file
            else {}
        )
        if args.action == "dataset.register":
            if not args.file:
                raise ChartError("需要 --file")
            path = Path(args.file).expanduser().resolve()
            if path.stat().st_size > MAX_BYTES:
                raise ChartError("数据文件超过 8 MB，请先准备较小的数据视图")
            result = store.register(
                path.name, path.read_text(encoding="utf-8-sig"), {"source_path": str(path)}
            )
        elif args.action == "dataset.inspect":
            result = store.dataset(args.dataset)
        elif args.action == "chart.template":
            result = {"spec": store.template(**payload)}
        elif args.action == "chart.create":
            result = store.create(
                **payload,
                author="agent",
                provenance={"session_id": os.environ.get("AGENTVAST_CLAUDE_SESSION_ID")},
            )
        elif args.action == "chart.validate":
            _, worker, result = store.prepare(
                payload["dataset_id"], payload["spec"], payload.get("interactions")
            )
        elif args.action == "chart.get":
            result = store.get(args.chart, args.revision, effective=False)
        elif args.action == "chart.patch":
            result = store.revise(args.chart, author="agent", **payload)
        elif args.action == "chart.publish":
            if not args.revision:
                raise ChartError("需要 --revision，明确发布版本")
            result = store.publish(args.chart, args.revision)
        else:
            result = store.get(args.chart, args.revision, effective=False)
            result = {k: result[k] for k in ("chart_id", "revision", "render_id", "quality")}
        if isinstance(result, dict):
            result.pop("effective_spec", None)
            if "chart_id" in result:
                result["preview_png"] = str(
                    store.asset(result["chart_id"], result["revision"], "preview.png")
                )
                result["preview_svg"] = str(
                    store.asset(result["chart_id"], result["revision"], "preview.svg")
                )
                result["document_path"] = str(
                    store.asset(result["chart_id"], result["revision"], "document.json")
                )
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (ChartError, OSError, ValueError, TypeError, KeyError) as e:
        print(
            json.dumps(
                {"error": str(e), **(e.details if isinstance(e, ChartError) else {})},
                ensure_ascii=False,
            ),
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
