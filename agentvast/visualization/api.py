from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field
import subprocess
import asyncio
import json

from .workflow import Workflow
from . import studio, checkpoints as cp, conversation as chat


class Upload(BaseModel):
    filename: str
    content: str = Field(max_length=8 * 1024 * 1024)
    question: str = Field(min_length=1, max_length=6000)


class PipelineUpload(Upload):
    request_id: str
    finding: str = Field(default='',max_length=6000)


class PipelineExample(BaseModel):
    request_id: str


class PipelineStart(BaseModel):
    retry: bool = False


class Response(BaseModel):
    decision: str
    user_message: str = Field(min_length=1, max_length=6000)
    state_version: int
    presentation_digest: str


class Message(BaseModel):
    message_id: str
    content: str = Field(min_length=1, max_length=6000)
    checkpoint: str
    presentation_digest: str
    intent: str = "discuss"
    candidate_id: str | None = None
    deliver: bool = False
    confirmations: dict[str,str] = Field(default_factory=dict)


class ReviewFeedback(BaseModel):
    id: str
    kind: str
    content: str = Field(min_length=1, max_length=6000)
    checkpoint: str
    presentation_digest: str
    confirmations: dict[str, str] = Field(default_factory=dict)


def create_studio_router(project, prepare_agent=None, deliver_message=None, prefix="/api/visual-studio", branch_reviews=None):
    router = APIRouter(prefix=prefix)
    store = Workflow(project)

    def call(fn, *args):
        try:
            return fn(*args)
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
            raise HTTPException(409, detail=str(error))

    @router.get("/runs")
    def runs():
        return {"runs": call(studio.listing, store), "project": str(store.project)}

    @router.post("/runs")
    def create(request: Upload):
        return call(studio.create, store, request.filename, request.content, request.question)

    @router.post("/demo")
    def demo():
        return call(studio.demo, store)

    @router.get("/runs/{run}")
    def get(run: str):
        return call(studio.detail, store, run)

    @router.get("/runs/{run}/conversation")
    def conversation(run: str):
        return dict(call(studio.detail,store,run), thread=call(chat.thread,store,run))

    @router.get("/runs/{run}/review-panel")
    def review_panel(run: str):
        from . import review_panel as review
        value=call(review.snapshot, store, run)
        if branch_reviews and hasattr(branch_reviews,'augment'):
            value=call(branch_reviews.augment,run,value)
        return dict(value,execution_mode=getattr(branch_reviews,'mode','branch') if branch_reviews else 'manual')

    @router.post("/pipeline/runs")
    async def pipeline_create(request: PipelineUpload):
        if not branch_reviews or getattr(branch_reviews,'mode',None)!='sdk':raise HTTPException(409,detail='持续会话服务未启用')
        try:
            run=await branch_reviews.create(request.model_dump())
            return review_panel(run)
        except (ValueError,OSError,KeyError) as error:raise HTTPException(409,detail=str(error))

    @router.post("/pipeline/example")
    async def pipeline_example(request: PipelineExample):
        if not branch_reviews or getattr(branch_reviews,'mode',None)!='sdk':raise HTTPException(409,detail='持续会话服务未启用')
        try:
            run=await branch_reviews.example(request.request_id)
            return review_panel(run)
        except (ValueError,OSError,KeyError) as error:raise HTTPException(409,detail=str(error))

    @router.post("/runs/{run}/pipeline/start")
    async def pipeline_start(run: str, request: PipelineStart):
        if not branch_reviews or not hasattr(branch_reviews,'start'):raise HTTPException(409,detail='持续会话服务未启用')
        try:
            await branch_reviews.start(run,retry=request.retry)
            return review_panel(run)
        except (ValueError,OSError,KeyError) as error:raise HTTPException(409,detail=str(error))

    @router.get("/runs/{run}/events")
    async def pipeline_events(run: str, request: Request):
        call(store.folder,run)
        if not branch_reviews or not hasattr(branch_reviews,'events'):raise HTTPException(409,detail='事件推送未启用')
        try: cursor=int(request.headers.get('last-event-id','0'))
        except ValueError: cursor=0
        async def stream():
            nonlocal cursor
            yield 'data: {"kind":"connected"}\n\n'
            while not await request.is_disconnected():
                batch=branch_reviews.events(run,cursor)
                for event in batch:
                    cursor=event['seq']
                    yield 'id: '+str(cursor)+'\ndata: '+json.dumps(event,ensure_ascii=False)+'\n\n'
                if not batch:yield ': keepalive\n\n'
                await asyncio.sleep(1)
        return StreamingResponse(stream(),media_type='text/event-stream',headers={'Cache-Control':'no-cache','X-Accel-Buffering':'no'})

    @router.post("/runs/{run}/pipeline/stop")
    async def pipeline_stop(run: str):
        if not branch_reviews or not hasattr(branch_reviews,'stop'):raise HTTPException(409,detail='此服务不支持暂停')
        try:
            await branch_reviews.stop(run)
            return review_panel(run)
        except (ValueError,OSError) as error:raise HTTPException(409,detail=str(error))

    @router.post("/runs/{run}/review-panel/feedback")
    async def review_feedback(run: str, request: ReviewFeedback):
        from . import review_panel as review
        record = call(review.submit, store, run, request.model_dump())
        if branch_reviews:
            try:return await branch_reviews.submit(run, record['id'])
            except (OSError,ValueError,KeyError) as error:raise HTTPException(409,detail=str(error))
        return record

    @router.post("/runs/{run}/review-panel/feedback/{feedback_id}/execute")
    async def execute_review(run: str, feedback_id: str):
        if not branch_reviews:
            raise HTTPException(409, detail="此服务未启用 Agent 执行")
        try:
            return await branch_reviews.submit(run, feedback_id, retry=True)
        except (OSError, ValueError, KeyError) as error:
            raise HTTPException(409, detail=str(error))

    @router.get("/runs/{run}/context")
    def context(run: str, checkpoint: str | None = None, digest: str | None = None):
        return call(chat.pack,store,run,checkpoint,digest)

    @router.get("/runs/{run}/messages/{message_id}/context")
    def message_context(run: str, message_id: str):
        return call(chat.context_for,store,run,message_id)

    async def dispatch(run, message_id):
        call(chat.claim_delivery,store,run,message_id)
        if deliver_message:
            try:
                result=await deliver_message(store.project,call(chat.prompt,store,run,message_id))
            except Exception:
                result=dict(status="uncertain",reason="投递未确认；请检查运行详情后再决定是否重发。")
        else:
            result=dict(status="unavailable",reason="当前预览没有连接Claude；消息和上下文已保存。")
        call(chat.delivery,store,run,message_id,result)

    @router.post("/runs/{run}/messages/{message_id}/send")
    async def send_saved(run: str, message_id: str):
        await dispatch(run,message_id)
        return dict(call(studio.detail,store,run),thread=call(chat.thread,store,run))

    @router.post("/runs/{run}/messages")
    async def message(run: str, request: Message):
        value = request.model_dump()
        record, fresh = call(chat.post,store,run,value)
        if fresh and request.deliver:
            await dispatch(run,record["id"])
        elif fresh and request.intent == "confirm":
            scope=request.confirmations or {request.checkpoint:request.presentation_digest}
            for key in cp.ORDER:
                if key not in scope:
                    continue
                state = call(cp.status,store,run)
                call(cp.respond,store,run,key,dict(decision="accept",user_message=request.content,source="conversation"),state["state_version"],scope[key])
            folder=store.folder(run)
            if (folder/"studio-demo.json").is_file():
                if request.checkpoint=="abstraction":
                    call(studio.demo_encoding,store,run)
                elif request.checkpoint=="encoding":
                    call(studio.demo_render,store,run)
            call(chat.delivery,store,run,record["id"],dict(status="local_confirmed",reason="确认已记录；示例产物由预置流程准备，非AI回复。"))
        return dict(call(studio.detail,store,run),thread=call(chat.thread,store,run))

    @router.post("/runs/{run}/checkpoints/{checkpoint}/respond")
    def respond(run: str, checkpoint: str, request: Response):
        call(cp.respond, store, run, checkpoint, dict(decision=request.decision, user_message=request.user_message, source="web_ui"), request.state_version, request.presentation_digest)
        return call(studio.detail, store, run)

    @router.post("/runs/{run}/demo-encoding")
    def encoding(run: str):
        return call(studio.demo_encoding, store, run)

    @router.post("/runs/{run}/demo-render")
    def render(run: str):
        return call(studio.demo_render, store, run)

    @router.post("/runs/{run}/agent-request")
    async def agent(run: str):
        content = call(studio.prompt, store, run)
        if prepare_agent:
            return await prepare_agent(store.project, content)
        return {"feedback": {"prompt": content, "status": "draft"}, "delivery": {"can_send": False, "reason": "复制指令到Claude Code继续"}}

    @router.post("/runs/{run}/finish")
    def finish(run: str):
        _, manifest = call(store.state, run)
        call(store.finish, run, manifest["head"])
        return call(studio.detail, store, run)

    @router.get("/runs/{run}/assets/{revision}/{name}")
    def asset(run: str, revision: int, name: str):
        if name not in {"index.html", "chart.svg", "preview.png"}:
            raise HTTPException(404)
        _, folder, _ = call(store.version, run, revision)
        headers = {"Cache-Control": "no-store", "Content-Security-Policy": "sandbox allow-scripts; default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; connect-src 'none'"}
        return FileResponse(folder / "bundle" / name, headers=headers)

    return router
