"""Web-facing task documents and explicitly labelled local demo helpers."""
from pathlib import Path
import shutil
import subprocess
import sys
import uuid

from .workflow import Workflow, read, write, require
from . import checkpoints as cp

REPO = Path(__file__).resolve().parents[2]


def detail(store, run):
    folder, manifest = store.state(run)
    state = cp.status(store, run)
    presentations = {k: cp.document(folder, e) for k, e in state["checkpoints"].items()}
    reviews, versions = [], []
    for p in sorted((folder / "versions").glob("*/record.json"), key=lambda p: int(p.parent.name)):
        _, _, record = store.version(run, int(p.parent.name))
        versions.append(record)
        if record.get("review"):
            _, _, report = store.reviewed(run, record["revision"])
            reviews.append(dict(revision=record["revision"], report=report))
    history = [read(p) for p in sorted((folder / "interactions").glob("*.json"))]
    return dict(run_id=run, manifest=manifest, state=state, presentations=presentations,
                brief=read(folder / "brief.json"), profile=read(folder / "profile.json"),
                sample=read(folder / "data.json")[:8], versions=versions, reviews=reviews, history=history,
                demo=(folder / "studio-demo.json").is_file())


def listing(store):
    result = []
    for p in store.root.glob("vis_*/manifest.json"):
        value = read(p)
        if value.get("interactive"):
            brief = read(p.parent / "brief.json")
            result.append(dict(run_id=value["run_id"], title=brief["question"], status=value["status"], created_at=value["created_at"]))
    return sorted(result, key=lambda d: d["created_at"], reverse=True)


def create(store, filename, content, question, finding=None):
    require(question.strip(), "请填写分析问题")
    require(Path(filename).suffix.lower() in {".csv", ".json"}, "请选择 CSV 或 JSON")
    from agentvast.charting.data import parse_dataset
    parse_dataset(filename, content)
    source = store.root / "uploads" / (uuid.uuid4().hex + Path(filename).suffix.lower())
    source.parent.mkdir(parents=True, exist_ok=True)
    source.write_text(content, encoding="utf-8")
    brief = dict(subtask_id="uploaded-data", question=question, finding="尚待 Agent 分析与核查。", finding_status="exploration",
                 data_preparation="用户上传的扁平数据，尚未进行派生处理。", evidence=[dict(path=str(source), locator="全部上传记录")], limitations=["当前没有经过核查的分析结论。"])
    if finding and finding.strip():
        brief.update(finding=finding.strip(),finding_status='hypothesis',limitations=['用户提供的分析结论尚待依据数据核查。'])
    run = store.init(source, brief, interactive=True)
    profile = run["profile"]
    cp.present(store, run["run_id"], "problem", dict(question=question, scope=f"{filename} · {profile['row_count']} 行 · {profile['field_count']} 个字段",
                finding=brief["finding"], limitations=brief["limitations"]), 0)
    return detail(store, run["run_id"])


def demo(store):
    source = REPO / "result/run_interactive_demo_20261124"
    require((source / "demo.json").is_file(), "本机尚无 MC2 示例数据；请先运行 examples/visualization/interactive_demo.py，或上传自己的数据。")
    seed = read(source / "demo.json")
    prior = Path(seed["folder"])
    run = store.init(source / "view.json", read(source / "brief.json"), preparation=REPO / "examples/visualization/interactive_demo.py", interactive=True)
    folder = Path(run["folder"])
    write(folder / "studio-demo.json", {"mode": "preset_demo", "note": "真实MC2数据；预置设计用于界面测试，不是实时AI生成。"})
    for key in ("problem", "abstraction"):
        payload = cp.document(prior, seed["state"]["checkpoints"][key])["content"]
        cp.present(store, run["run_id"], key, payload, cp.status(store, run["run_id"])["state_version"])
    return detail(store, run["run_id"])


def demo_encoding(store, run):
    folder, manifest = store.state(run)
    require((folder / "studio-demo.json").is_file(), "仅预置示例支持此操作；真实任务请交给 Claude。")
    cp.approved(folder, manifest, ("problem", "abstraction"))
    require(manifest["head"] == 0, "已有图表，请使用 Agent 进行后续修订")
    row_count = read(folder / "profile.json")["row_count"]
    candidates = [dict(id="aligned", chart_family="对齐事件图", rationale="共享秒数轴，比较三次发帖附近的行为与间隔。", risk="只回答局部时序，不能代替完整传播过程。"),
                  dict(id="matrix", chart_family="行为序列矩阵", rationale="紧凑比较行为顺序。", risk="难以直接表达精确时间间隔。"),
                  dict(id="network", chart_family="委派关系网络", rationale="展示 Agent 之间的明确任务转交。", risk="不适合直接比较局部秒数。")]
    encodings = dict(x=dict(field="seconds", meaning="相对发帖时间，单位秒", domain=[-3, 3]),
                     y=dict(field="topic", meaning="一行对应一个文件主题"),
                     color=dict(field="action", meaning="行为类型：委派蓝色，发帖珊瑚色，删除金色"),
                     shape=dict(field="action", meaning="委派圆点、发帖菱形、删除叉号"))
    spec = dict(task_abstraction="比较三个发帖片段的行为类型和时间间隔。", data_abstraction="事件表；按主题分组，横轴使用定量秒数。",
                visual_goal="直接看出局部时序是否相似，并点击回溯证据。", layout="三条对齐事件带，共用线性秒数轴。", expected_focal_point="发帖零点及其前后行为。",
                candidates=candidates, selected_candidate="aligned", encodings=encodings,
                transformations=[f"初稿仅显示发帖前后3秒内的精确文件引用；全部{row_count}条数据继续保留。"],
                annotations=[dict(x=x, group="HiddenOrca", text=t, offset=33) for x,t in [(-2,"委派读取任务"),(0,"发帖"),(1,"删除指令文件"),(2,"删除正文文件")]],
                interactions=["点击或键盘选择标记，查看原始事件ID、文件和来源位置。"],
                preserve=["不制造因果箭头", "保留源数据与事件ID", "明确只展示局部窗口"],
                style=dict(width=1100, height=550, title="三次发帖的局部行为时序", subtitle="初稿窗口：发帖前后3秒 · 不是完整委派链", zero_label="发帖 0", tick_suffix="s",
                           palette={"queue_subordinate_task":"#427f9c", "saidit_post":"#e36749", "delete_file":"#a88445"}, footnote="三个预先指定主题的精确引用；相似时序不证明因果，也不是正常基线。"),
                case_grounding=[], no_case_reason="预置界面示例，未在此操作中检索论文；真实创作可调用案例工具。")
    store.design(run, spec, 0)
    cp.present(store, run, "encoding", dict(candidates=candidates, encodings=encodings,
        rationale="先用局部窗口验证时间比较编码；若需要完整委派链，请提出意见交给Claude重新设计。", interactions=spec["interactions"],
        scope=spec["transformations"], selected_candidate="aligned"), cp.status(store, run)["state_version"])
    return detail(store, run)


def demo_render(store, run):
    folder, manifest = store.state(run)
    require((folder / "studio-demo.json").is_file(), "仅预置示例支持此操作")
    cp.approved(folder, manifest, ("problem", "abstraction", "encoding"))
    require(manifest["head"] == 0, "已有示例初稿；后续修改请交给Claude。")
    # Explicit demo transformation, retaining the immutable full dataset and its row IDs.
    source = (REPO / "agentvast/visualization/assets/render-starter.mjs").read_text()
    source = source.replace("const rows=load(path.join(runDir,'data.json'));", "const rows=load(path.join(runDir,'data.json')).filter(r=>Math.abs(r.seconds)<=3);")
    working = folder / "working-demo"
    working.mkdir(exist_ok=True)
    script = working / "generate.mjs"
    script.write_text(source)
    import os
    fallback = Path.home() / ".cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node"
    node = os.environ.get("AGENTVAST_NODE") or (str(fallback) if fallback.is_file() else shutil.which("node"))
    require(node, "未找到Node运行环境")
    try:
        subprocess.run([node, str(script), str(folder), str(working / "bundle"), str(REPO / "frontend/node_modules")], check=True, capture_output=True, timeout=45)
    except subprocess.CalledProcessError as error:
        raise ValueError("D3渲染失败：" + error.stderr.decode(errors="replace")[-1000:])
    record = store.commit(run, working / "bundle", 0)
    cp.present(store, run, "prototype", dict(summary="D3/SVG 示例初稿：从完整数据中显示发帖前后3秒的记录。",
        evaluation={"结构检查":"已通过", "视觉与分析评审":"尚待Agent或用户检查；没有生成模型评分。"}, changes=["按照已确认的预置编码生成初稿。"], revision=record["revision"]), cp.status(store, run)["state_version"])
    return detail(store, run)


def prompt(store, run):
    value = detail(store, run)
    folder = store.folder(run)
    helper = REPO / "claude-observer-plugin/skills/visualize/scripts/visualize.py"
    latest_reply = next((e for e in reversed(value["history"]) if e.get("action") == "reply"), None)
    return ("请调用 agentvast-observer:visualize，继续已有的交互式可视化任务，不要新建run。\n"
            f"项目目录：{store.project}\nrun_id：{run}\n任务目录：{folder}\n工具入口：{sys.executable} {helper}\n"
            "先读取checkpoint.status、brief、profile和interactions中的实际用户意见。网页确认已经记录，不要替用户重复确认。"
            "若存在修改意见，先修改相应设计/抽象，注册新的展示；到下一个未确认节点停止，等待用户在网页反馈。"
            "按Skill执行设计/渲染/实际评审；保持数据与代码版本，禁止把预置示例当成AI设计成果。\n"
            f"当前下一节点：{value['state']['next_checkpoint']}\n最近已保存用户意见：{latest_reply or '无'}")
