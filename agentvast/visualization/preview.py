"""Design review service beside the existing runtime; never restarts Claude.

Review submissions continue one dedicated SDK session per visual task.
Legacy conversation endpoints remain compatible and require explicit Send clicks.
"""
import argparse
import asyncio
import json
from pathlib import Path
import urllib.request
import urllib.error
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
import uvicorn

from .api import create_studio_router


def runtime(method, path, value=None):
    request=urllib.request.Request("http://127.0.0.1:8765"+path,
            data=json.dumps(value).encode() if value is not None else None,
            headers={"Content-Type":"application/json"},method=method)
    with urllib.request.urlopen(request,timeout=20) as response:
        return json.load(response)


async def deliver(project, prompt):
    from agentvast.observer.event_feedback import save_feedback
    from agentvast.observer.store import utc_now
    try:
        status=await asyncio.to_thread(runtime,"GET","/api/terminal")
        session=status.get("session")
        if not session or session.get("state")!="running":
            return dict(status="unavailable",reason="Claude尚未连接；消息已保存，连接后可重新发送。")
        if Path(session["project_root"]).resolve()!=project:
            return dict(status="unavailable",reason="当前Claude属于另一项目，原会话已保留。")
        sid=session["claude_session_id"]
        value=dict(feedback_id="feedback_"+uuid.uuid4().hex[:24],session_id=sid,status="draft",prompt=prompt,
                   content="连续可视化创作对话",created_at=utc_now(),project_root=str(project),kind="visualization_request")
        save_feedback(value)
        base=f"/api/observations/{sid}/event-feedback/{value['feedback_id']}"
        target=await asyncio.to_thread(runtime,"GET",base)
        if not target["delivery"]["can_send"]:
            return dict(status="busy",reason=target["delivery"]["reason"])
        await asyncio.to_thread(runtime,"POST",base+"/send",dict(terminal_session_id=target["delivery"]["terminal_session_id"]))
        return dict(status="sent",reason="已发送到同一Claude会话，等待回复。",session_id=sid)
    except (OSError, ValueError, KeyError):
        return dict(status="uncertain",reason="无法确认投递结果；请查看运行详情，不自动重发。")


def create_app(project):
    from .workflow import Workflow
    from .sdk_pipeline import SdkPipeline
    branches=SdkPipeline(Workflow(project))
    @asynccontextmanager
    async def lifespan(app):
        branches.recover()
        yield
        await branches.close()
    app=FastAPI(title="Visualization design review", lifespan=lifespan)
    app.state.review_branches=branches
    app.include_router(create_studio_router(Path(project).resolve(),deliver_message=deliver,prefix="/api/visual-conversation",branch_reviews=branches))

    @app.get("/api/visual-conversation/runtime")
    async def status():
        try:
            return await asyncio.to_thread(runtime,"GET","/api/terminal")
        except OSError:
            return {"session":None}

    @app.post("/api/visual-conversation/runtime/connect")
    async def connect():
        try:
            prior=await asyncio.to_thread(runtime,"GET","/api/terminal")
            if prior.get("session",{} ) and prior["session"].get("state")=="running":
                if Path(prior["session"]["project_root"]).resolve()!=Path(project).resolve():
                    raise HTTPException(409,"当前Claude属于另一项目，未中断它。")
                return prior
            return await asyncio.to_thread(runtime,"POST","/api/terminal",dict(project_root=str(Path(project).resolve()),full_permissions=False))
        except OSError as error:
            raise HTTPException(409,str(error))
    return app


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--project",type=Path,required=True)
    p.add_argument("--port",type=int,default=8767)
    args=p.parse_args()
    uvicorn.run(create_app(args.project),host="127.0.0.1",port=args.port)


if __name__=="__main__":
    main()
