"""Serve the standalone VA application on loopback only."""
import argparse
from pathlib import Path

import uvicorn
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from .mc2_api import create_mc2_router


def create_app(project=None):
    root = Path(project).resolve() if project else Path(__file__).resolve().parents[1]
    app = FastAPI(title="VAST VA", docs_url="/api/docs", redoc_url=None)
    app.include_router(create_mc2_router(root))
    dist = root / "frontend" / "dist"
    if dist.is_dir():
        app.mount("/", StaticFiles(directory=str(dist), html=True), name="frontend")
    return app


def main():
    parser = argparse.ArgumentParser(description="Standalone VAST visual analytics")
    parser.add_argument("--project", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--port", type=int, default=18765)
    args = parser.parse_args()
    uvicorn.run(create_app(args.project), host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
