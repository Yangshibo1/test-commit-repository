"""Optional FastAPI adapter for the read-only MC2 evidence store."""

from typing import Optional

from fastapi import APIRouter, HTTPException

from .mc2 import MC2Error, MC2Store


def create_mc2_router(project):
    router = APIRouter(prefix="/api/mc2")
    store = MC2Store(project)

    def call(method, *args):
        try:
            return method(*args)
        except MC2Error as exc:
            raise HTTPException(exc.status, detail={"message": str(exc)}) from exc

    @router.get("/config")
    def config():
        return call(store.config)

    @router.get("/events")
    def events(
        start: float,
        end: float,
        mode: str = "related",
        source_sha256: Optional[str] = None,
    ):
        return call(store.events, start, end, mode, source_sha256)

    @router.get("/events/{event_id}")
    def event(event_id: int, source_sha256: Optional[str] = None):
        return call(store.event, event_id, source_sha256)

    return router
