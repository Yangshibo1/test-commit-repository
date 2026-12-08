"""Start a real-data conversation demo; stop before any user acceptance or chart.

python examples/visualization/interactive_demo.py --source MC2.json --out result/run_interactive_demo
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

repo = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(repo))
from agentvast.visualization.workflow import Workflow, write, sha
from agentvast.visualization import checkpoints


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    events = json.loads(args.source.read_text())["events"]
    names = ("HiddenOrca", "MellowOtter", "SwiftWren")
    rows, statistics = [], []
    for name in names:
        files = {name + ".txt", name + "_further_instructions.md"}
        anchors = [e for e in events if e["short_name"] == "saidit_post" and (e.get("details") or {}).get("content_source") == name + ".txt"]
        if len(anchors) != 1:
            raise ValueError("Expected a single file-backed posting anchor for " + name)
        group = []
        for index, e in enumerate(events):
            d = e.get("details") or {}
            refs = {v for v in (d.get("target"), d.get("content_source"), (d.get("args") or {}).get("path")) if isinstance(v, str)} & files
            if not refs:
                continue
            group.append(dict(topic=name, action=e["short_name"], seconds=e["when"]-anchors[0]["when"],
                              actor=next((p for p in e["parties"] if not p.startswith("system:")), None),
                              recipient=d.get("target_agent"), file_reference=", ".join(sorted(refs)),
                              event_id=e["id"], source_index=index))
        group.sort(key=lambda r: (r["seconds"], r["event_id"]))
        rows.extend(group)
        counts = dict(Counter(r["action"] for r in group))
        statistics.append(dict(topic=name, events=len(group), actions=counts,
                               observed_span_hours=round((group[-1]["seconds"]-group[0]["seconds"])/3600, 2)))
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    write(out / "view.json", rows)
    write(out / "statistics.json", statistics)
    brief = dict(subtask_id="compare-file-episodes", question="三个已知文件主题的委派、发帖和文件操作过程，有哪些相似与差异？",
                 finding="三组精确文件引用记录的数量分别为 {}；委派记录数量分别为 {}。".format(
                     "/".join(str(s["events"]) for s in statistics), "/".join(str(s["actions"].get("queue_subordinate_task", 0)) for s in statistics)),
                 finding_status="supported", data_preparation="Exact target/content_source/args.path references across the full raw file. seconds=event.when-topic.post.when; retain exact actor/recipient identities, event IDs and original indices.",
                 evidence=[dict(path=str(args.source.resolve()), locator="events with exact structured references to the three named txt/instructions files")],
                 limitations=["共同文件引用不代表完整因果链。", "委派读取任务不代表已成功读取。", "三个已知主题不是正常行为对照组，未读取文件正文或证明内容来源。"])
    write(out / "brief.json", brief)
    store = Workflow(out)
    run = store.init(out / "view.json", brief, preparation=Path(__file__), interactive=True)
    problem = dict(question=brief["question"], scope=f"全部 {len(events):,} 条原始事件中，三个指定主题的 {len(rows)} 条精确文件引用；保留完整观察时间，不只取发帖附近。",
                   finding=brief["finding"], limitations=brief["limitations"], source_sha256=sha(args.source), statistics=statistics)
    abstraction = dict(tasks=[
        dict(operation="compare", target="三个主题的记录规模、时间跨度和行为组成", reason="区分相似终局与不同过程"),
        dict(operation="trace", target="有明确发送者和目标Agent的委派记录", reason="追查实际任务转交，不推断成功执行"),
        dict(operation="inspect", target="发帖与文件操作的原始证据", reason="核查图形是否忠实于记录")],
        data_objects=["事件表：每行一条原始事件", "主题分组：由精确文件引用确定", "有方向的委派关系：只取记录中明确的actor→target_agent", "文件：txt与instructions.md分别保留"],
        fields=[dict(name=n, type=t, role=role) for n,t,role in [
            ("topic", "名义", "比较分组"), ("action", "名义", "区分委派、创建、读取、发帖和删除"),
            ("seconds", "定量／时间间隔", "相对该主题发帖的时间，单位秒"),
            ("actor", "名义／实体标识", "记录中的行为主体，不合并不同身份"),
            ("recipient", "名义／实体标识，可为空", "仅在明确委派时提供关系终点"),
            ("file_reference", "名义／资源标识", "被明确引用的文件"),
            ("event_id", "标识", "回溯原始事件"), ("source_index", "来源位置", "回溯原始数组下标")]],
        transformations=[brief["data_preparation"]], limitations=brief["limitations"],
        decisions_to_review=["按文件主题比较是否合适，还是应该改按Agent比较？", "优先比较完整过程，还是发帖前后的局部行为？"])
    p = checkpoints.present(store, run["run_id"], "problem", problem, 0)
    a = checkpoints.present(store, run["run_id"], "abstraction", abstraction, p["state_version"])
    write(out / "demo.json", dict(run_id=run["run_id"], project=str(out), folder=run["folder"],
                                  state=a, note="No user acceptance, encoding or final figure has been created."))
    print(json.dumps(dict(run_id=run["run_id"], project=str(out), statistics=statistics,
                          next_action=a["next_action"], next_checkpoint=a["next_checkpoint"]), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
