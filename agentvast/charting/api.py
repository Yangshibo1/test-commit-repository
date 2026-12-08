"""Optional web adapter. The chart store and CLI also run without the web app."""

from typing import Any, Dict, List, Optional
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from .data import ChartError
from .store import ChartStore


class DatasetRequest(BaseModel):
    filename: str
    content: str


class ChartRequest(BaseModel):
    dataset_id: str
    goal: str
    spec: Dict[str, Any]
    design: Dict[str, Any] = Field(default_factory=dict)
    interactions: List[str] = Field(default_factory=lambda: ["tooltip"])


class TemplateRequest(BaseModel):
    dataset_id: str
    kind: str
    x: str
    y: str
    color: Optional[str] = None
    title: str = ""
    aggregate: Optional[str] = None


class ReviseRequest(BaseModel):
    base_revision: int
    request_id: str
    changes: Dict[str, Any]
    note: str = "网页修改图表"


class AgentRequest(BaseModel):
    dataset_id: str
    chart_id: Optional[str] = None
    content: str


def create_chart_router(project, prepare_agent=None):
    router = APIRouter(prefix="/api/charting")

    def call(method, *args, **kwargs):
        try:
            return method(*args, **kwargs)
        except ChartError as e:
            raise HTTPException(e.status, detail={"message": str(e), **e.details})

    def store():
        return ChartStore(project)

    @router.get("/config")
    def config():
        return {
            "project_root": str(project),
            "chart_types": ["bar", "line", "scatter", "heatmap"],
            "theme": "analysis-default/1",
            "max_rows": 20000,
            "max_bytes": 8 * 1024 * 1024,
        }

    @router.get("/datasets")
    def datasets():
        return {"datasets": store().datasets()}

    @router.post("/datasets")
    def register(request: DatasetRequest):
        return call(store().register, request.filename, request.content)

    @router.get("/datasets/{dataset_id}")
    def inspect(dataset_id: str):
        return call(store().dataset, dataset_id)

    @router.post("/template")
    def template(request: TemplateRequest):
        return {"spec": call(store().template, **request.model_dump())}

    @router.get("/charts")
    def charts():
        return {"charts": store().charts()}

    @router.post("/charts")
    def create(request: ChartRequest):
        return call(
            store().create,
            **request.model_dump(),
            author="human",
            provenance={"creation_mode": "manual_spec"},
        )

    @router.post("/validate")
    def validate(request: ChartRequest):
        _, result, quality = call(
            store().prepare, request.dataset_id, request.spec, request.interactions
        )
        return {"validation": quality, "versions": result["versions"]}

    @router.get("/charts/{chart_id}")
    def get(chart_id: str, revision: Optional[int] = None):
        return call(store().get, chart_id, revision)

    @router.get("/charts/{chart_id}/history")
    def history(chart_id: str):
        return {"revisions": store().history(chart_id)}

    @router.patch("/charts/{chart_id}")
    def revise(chart_id: str, request: ReviseRequest):
        return call(
            store().revise,
            chart_id,
            request.base_revision,
            request.request_id,
            request.changes,
            note=request.note,
        )

    @router.post("/charts/{chart_id}/preview")
    def preview(chart_id: str, revision: Optional[int] = None):
        doc = call(store().get, chart_id, revision, effective=False)
        return {
            "chart_id": chart_id,
            "revision": doc["revision"],
            "render_id": doc["render_id"],
            "png": f"/api/charting/charts/{chart_id}/assets/{doc['revision']}/preview.png",
            "svg": f"/api/charting/charts/{chart_id}/assets/{doc['revision']}/preview.svg",
            "quality": doc["quality"],
        }

    @router.post("/charts/{chart_id}/publish")
    def publish(chart_id: str, revision: int):
        return call(store().publish, chart_id, revision)

    @router.get("/charts/{chart_id}/assets/{revision}/{kind}")
    def asset(chart_id: str, revision: int, kind: str):
        path = call(store().asset, chart_id, revision, kind)
        media = (
            "image/png"
            if kind.endswith(".png")
            else "image/svg+xml" if kind.endswith(".svg") else "application/json"
        )
        return FileResponse(
            path,
            media_type=media,
            headers={"Cache-Control": "no-cache", "X-Content-Type-Options": "nosniff"},
        )

    if prepare_agent:

        @router.post("/agent-feedback")
        async def feedback(request: AgentRequest):
            try:
                return await prepare_agent(
                    store(), request.dataset_id, request.chart_id, request.content
                )
            except ChartError as e:
                raise HTTPException(e.status, detail={"message": str(e), **e.details})

    return router
