import json
import os
from pathlib import Path
import shutil
import subprocess
from .data import ChartError


def render_spec(source, rows, profile, options, render=True):
    repo = Path(__file__).resolve().parents[2]
    candidates = [
        os.environ.get("AGENTVAST_NODE"),
        shutil.which("node"),
        str(Path.home() / ".cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node"),
    ]
    node = next((p for p in candidates if p and Path(p).is_file()), None)
    worker = repo / "frontend/scripts/chart-render.mjs"
    if not node or not (repo / "frontend/node_modules/vega-lite").is_dir():
        raise ChartError("图表运行环境未就绪：需要 Node.js 和 frontend 的 npm 依赖", 503)
    try:
        run = subprocess.run(
            [node, str(worker)],
            input=json.dumps(
                {
                    "source": source,
                    "rows": rows,
                    "profile": profile,
                    "options": options,
                    "render": render,
                },
                ensure_ascii=False,
            ),
            text=True,
            capture_output=True,
            timeout=45,
            encoding="utf-8",
        )
        result = json.loads(run.stdout)
    except (subprocess.TimeoutExpired, ValueError, OSError) as e:
        raise ChartError("图表编译/渲染失败：" + str(e)[:350], 503)
    if not result.get("valid"):
        raise ChartError("Vega-Lite 校验或渲染失败", 422, {"validation": result})
    return result
