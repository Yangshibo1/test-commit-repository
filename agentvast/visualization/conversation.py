"""Durable conversation targets and explicit, inspectable context packets.

No semantic guesses: a normal message never approves a design. The agent can
interpret the user's words; the explicit confirm action is separately recorded.
"""
import json
import uuid
from datetime import datetime, timezone
from .workflow import read, write, require, text, sha
from . import checkpoints as cp


def now():
    return datetime.now(timezone.utc).isoformat()


def messages(folder):
    return [read(p) for p in sorted((folder / "conversation/messages").glob("*.json"))]


def locate(folder, message_id):
    require(isinstance(message_id, str) and len(message_id) == 36 and all(c in "0123456789abcdef-" for c in message_id), "Invalid message ID")
    path = folder / "conversation/messages" / (message_id + ".json")
    require(path.is_file(), "Unknown message")
    return path


def checked_target(store, run, stage, digest):
    folder, manifest = store.state(run)
    state = cp.status(store, run)
    require(stage in cp.ORDER, "Choose a design document to discuss")
    entry = state["checkpoints"].get(stage)
    require(entry and entry["digest"] == digest, "这份设计已经更新，请先查看新版再发送；输入内容仍保留。")
    require(entry["status"] != "stale", "所选设计已因上游变化过期，请讨论当前有效版本。")
    return folder, manifest, state, cp.document(folder, entry)


def pack(store, run, stage=None, digest=None, user_text="", candidate_id=None):
    folder, manifest = store.state(run)
    state = cp.status(store, run)
    if stage:
        folder, manifest, state, selected = checked_target(store, run, stage, digest)
        if candidate_id:
            require(candidate_id in [c["id"] for c in selected["content"].get("candidates", [])], "候选方案已变化，请重新选择")
    else:
        selected = None
    brief = read(folder / "brief.json")
    confirmed = []
    references = []
    for key in cp.ORDER:
        entry = state["checkpoints"].get(key)
        if not entry:
            continue
        doc = cp.document(folder, entry)
        item = dict(checkpoint=key, version=doc["presentation_version"], status=entry["status"], digest=entry["digest"], path=str(folder / entry["document"]))
        references.append(item)
        if entry["status"] == "accepted":
            confirmed.append(dict(item, content=doc["content"]))
    recent = sorted(messages(folder), key=lambda m: (m["created_at"], m["id"]))[-6:]
    feedback = [dict(checkpoint=e["checkpoint"], user_message=e["reply"]["user_message"], presentation_digest=e["presentation_digest"], journal_path=str(p))
                for p in sorted((folder / "interactions").glob("*.json"))
                for e in [read(p)] if e.get("action") == "reply" and e["reply"]["decision"] == "revise"]
    for item in feedback:
        current = state["checkpoints"].get(item["checkpoint"], {})
        item["status"] = "unresolved" if current.get("status") == "changes_requested" and current.get("digest") == item["presentation_digest"] else "historical"
    ledger=folder/'conversation/requirements.json'
    requirements=[n for n in read(ledger) if n['status']=='active'] if ledger.exists() else []
    return dict(schema="creation-context/1", run_id=run, project=str(store.project), state_version=state["state_version"],
                goal=brief["question"], finding=dict(text=brief["finding"], status=brief["finding_status"]),
                constraints=dict(requested_fields=brief.get("requested_fields", []), style_goal=brief.get("style_goal"), evidence_limits=brief["limitations"]),
                user_requirements=requirements,
                confirmed_decisions=confirmed,
                discussion=dict(checkpoint=stage, presentation_digest=digest, version=selected["presentation_version"] if selected else None,
                                candidate_id=candidate_id, content=selected["content"] if selected else None),
                current_user_message=user_text, recent_dialog=[{k:m.get(k) for k in ("id","role","content","intent","target")} for m in recent],
                feedback=[f for f in feedback if f['status']=='unresolved'],
                historical_feedback_refs=[{k:f[k] for k in ('checkpoint','presentation_digest','journal_path')} for f in feedback if f['status']=='historical'][-12:],
                next_checkpoint=state["next_checkpoint"],
                data=dict(path=str(folder/"data.json"), digest=manifest["snapshots"]["data.json"], profile_path=str(folder/"profile.json")),
                references=references, evidence_sources=brief["evidence"],
                instructions=["Current facts and accepted decisions are separate from drafts and historical feedback.",
                              "Preserve the user's exact words; do not treat a question or qualified agreement as approval.",
                              "Inspect referenced artifacts as needed. The snapshot is context, not proof of a finding."])


def post(store, run, value):
    require(value.get("intent", "discuss") in {"discuss", "confirm"}, "Unknown message intent")
    require(text(value.get("content")) and len(value["content"]) <= 6000, "请填写1至6000字的消息")
    require(not any(ord(c)<32 and c not in "\n\t" for c in value["content"]), "消息包含不支持的控制字符")
    message_id = value.get("message_id")
    try:
        require(str(uuid.UUID(message_id)) == message_id, "Invalid message ID")
    except (ValueError, TypeError, AttributeError):
        raise ValueError("Provide a UUID message_id for retry safety")
    folder = store.folder(run)
    path = folder / "conversation/messages" / (message_id + ".json")
    with store.locked(run):
        if path.is_file():
            existing = read(path)
            require(existing["request"] == value, "这个消息编号已经用于其他内容")
            return existing, False
        context = pack(store, run, value.get("checkpoint"), value.get("presentation_digest"), value["content"], value.get("candidate_id"))
        if value.get("intent") == "confirm":
            state=cp.status(store,run)
            scope=value.get("confirmations") or {value.get("checkpoint"):value.get("presentation_digest")}
            start=cp.ORDER.index(context["next_checkpoint"]) if context["next_checkpoint"] else len(cp.ORDER)
            end=cp.ORDER.index(value["checkpoint"])+1
            require(set(scope)==set(cp.ORDER[start:end]) and start<end, "确认范围需覆盖当前及前面的待确认草案")
            for key,expected in scope.items():
                require(state["checkpoints"].get(key,{}).get("digest")==expected and state["checkpoints"][key]["status"]=="presented", "确认范围中的设计已变化")
            # Confirming requires a current presentation but is carried out through
            # the agent after dispatch. Local demo mode can explicitly apply it.
        context["user_action"]={"intent":value.get("intent","discuss"),"confirmations":value.get("confirmations",{})}
        context_path = folder / "conversation/contexts" / (message_id + ".json")
        write(context_path, context)
        message = dict(id=message_id, role="user", content=value["content"], intent=value.get("intent","discuss"),
                       target=context["discussion"], created_at=now(), request=value,
                       context_path=str(context_path), context_sha256=sha(context_path),
                       delivery=dict(status="context_only" if not value.get("deliver") else "pending"))
        write(path, message)
    return message, True


def context_for(store, run, message_id):
    folder = store.folder(run)
    message = read(locate(folder, message_id))
    require(message.get("context_path"), "Message has no context packet")
    path = folder / "conversation/contexts" / (message_id + ".json")
    require(sha(path) == message["context_sha256"], "Context snapshot changed")
    return read(path)


def delivery(store, run, message_id, value):
    with store.locked(run) as folder:
        path = locate(folder, message_id)
        message = read(path)
        message["delivery"] = value
        write(path, message)
    return message


def claim_delivery(store, run, message_id):
    with store.locked(run) as folder:
        path=locate(folder,message_id)
        message=read(path)
        require(message['role']=='user', 'Only user messages can be delivered')
        require(message['delivery']['status'] in {'pending','context_only','unavailable','busy'}, '已发送或投递未确认的消息不能重复发送')
        checked_target(store,run,message['target']['checkpoint'],message['target']['presentation_digest'])
        message['delivery']={'status':'sending'}
        message.setdefault('attempts',[]).append({'at':now(),'action':'explicit_send'})
        write(path,message)
    return message


def reply(store, run, message_id, content):
    require(text(content) and len(content)<=16000, "Reply must contain user-facing text")
    with store.locked(run) as folder:
        source = read(locate(folder, message_id))
        require(source["role"] == "user", "Reply must refer to a user message")
        # One durable response per request; retries cannot duplicate or rewrite it.
        old = next((m for m in messages(folder) if m.get("in_reply_to")==message_id), None)
        if old:
            require(old["content"]==content, "已有回复，请发送新的讨论消息后继续")
            return old
        record = dict(id=str(uuid.uuid4()), role="assistant", content=content, in_reply_to=message_id,
                      created_at=now(), source="agent_reply_tool", target=source["target"])
        write(folder/"conversation/messages"/(record["id"]+".json"), record)
    return record


def remember(store, run, value):
    """An agent-selected exact user quote, never a replacement for the source."""
    with store.locked(run) as folder:
        source=read(locate(folder,value.get('message_id')))
        quote=value.get('quote')
        require(source['role']=='user' and text(quote) and quote in source['content'], 'Requirement must quote an actual user message exactly')
        path=folder/'conversation/requirements.json'
        ledger=read(path) if path.exists() else []
        old=next((n for n in ledger if n['message_id']==source['id'] and n['quote']==quote),None)
        if old:
            return old
        supersedes=value.get('supersedes',[])
        require(isinstance(supersedes,list) and set(supersedes)<={n['id'] for n in ledger},'Unknown requirement to supersede')
        note=dict(id=str(uuid.uuid4()),message_id=source['id'],quote=quote,interpretation=value.get('interpretation',''),
                  status='active',created_at=now(),provenance='Agent-selected exact user quote; interpretation is not independently validated')
        for n in ledger:
            if n['id'] in supersedes:
                n.update(status='superseded',superseded_by=note['id'])
        ledger.append(note)
        write(path,ledger)
    return note


def thread(store, run):
    folder = store.folder(run)
    result = messages(folder)
    for path in sorted((folder / "presentations").glob("*.json")):
        doc = read(path)
        result.append(dict(id="artifact-"+path.stem, role="artifact", created_at=datetime.fromtimestamp(path.stat().st_mtime,timezone.utc).isoformat(),
                           checkpoint=doc["checkpoint"], version=doc["presentation_version"], digest=sha(path), content=doc["content"]))
    return sorted(result, key=lambda m:(m["created_at"],m["id"]))


def prompt(store, run, message_id):
    import shlex, sys
    from .studio import REPO
    context = context_for(store, run, message_id)
    helper = REPO/"claude-observer-plugin/skills/visualize/scripts/visualize.py"
    command = f"{shlex.quote(sys.executable)} {shlex.quote(str(helper))}"
    return (f"继续同一个可视化创作会话。先阅读 {REPO/'claude-observer-plugin/skills/visualize/SKILL.md'}。\n"
            f"工具：{command}\n项目：{store.project}\nrun_id：{run}\n用户消息ID：{message_id}\n"
            "本次消息及其绑定的设计版本：\n"+json.dumps(context,ensure_ascii=False)+"\n"
            "先用 conversation.context --message-id 读取固定上下文，再读取checkpoint.status确认当前状态。"
            "若用户明确提出后续持续生效的要求，用conversation.remember保存原话quote和message_id；替换旧要求时用supersedes保留旧记录。不要把疑问或推测记成要求。"
            "普通讨论不等于确认；若用户追问就解释，若要求修改就更新对应设计。显式confirm意图仍须检查当前版本后记录checkpoint.respond。"
            "不要新建任务或向用户暴露复制Prompt/终端操作。把简短的用户可见答复写入JSON文件{content:...}，"
            f"调用 conversation.reply --run {run} --project {shlex.quote(str(store.project))} --message-id {message_id} --file FILE。"
            "答复说明改了什么、哪些保持不变、下一步讨论什么；不输出内部推理过程。按需更新展示文件，网页会同步呈现。")
