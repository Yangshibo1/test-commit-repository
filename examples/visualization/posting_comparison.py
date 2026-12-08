"""Prepare one evidence-backed MC2 subtask, not a complete VAST answer.

The three known file topics are an explicit study scope, not anomaly detection.
"""
import argparse
import hashlib
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    raw = args.source.read_bytes()
    events = json.loads(raw)["events"]
    digest = hashlib.sha256(raw).hexdigest()
    rows, groups = [], []
    for topic in ("HiddenOrca", "MellowOtter", "SwiftWren"):
        files = {topic + ".txt", topic + "_further_instructions.md"}
        anchors = [e for e in events if e["short_name"] == "saidit_post"
                   and (e.get("details") or {}).get("content_source") == topic + ".txt"]
        if len(anchors) != 1:
            raise ValueError("Expected one posting anchor for " + topic)
        anchor = anchors[0]
        group = []
        for index, event in enumerate(events):
            d = event.get("details") or {}
            refs = {v for v in (d.get("target"), d.get("content_source"), (d.get("args") or {}).get("path")) if isinstance(v, str)} & files
            delta = event["when"] - anchor["when"]
            if refs and abs(delta) <= 3:
                group.append(dict(topic=topic, seconds=delta, action=event["short_name"], event_id=event["id"],
                                  source_index=index, file_reference=", ".join(sorted(refs)), source_sha256=digest))
        group.sort(key=lambda r: (r["seconds"], r["event_id"]))
        groups.append(group)
        rows.extend(group)
    pattern = [("queue_subordinate_task", -2), ("saidit_post", 0), ("delete_file", 1), ("delete_file", 2)]
    if not all([(r["action"], r["seconds"]) for r in g] == pattern for g in groups):
        raise ValueError("Observed data do not support this example's repeated-offset finding; inspect before choosing another title")
    brief = dict(subtask_id="mc2-local-posting-pattern", question="三组已知文件主题的发帖前后是否存在相同时序？",
                 finding="三次记录均在委派后 2 秒发帖，发帖后第 1、2 秒分别删除指令文件和正文文件。",
                 finding_status="supported", data_preparation="Exact target/content_source/args.path references; retain events within ±3 seconds of each unique file-backed posting; seconds=when-anchor.when.",
                 evidence=[dict(path=str(args.source.resolve()), locator="events[id in {}]".format([r["event_id"] for r in rows]))],
                 limitations=["只覆盖三个预先指定主题的精确文件引用，不是完整行为链或正常基线；相似时序不证明因果。"])
    task = dict(goal=brief["question"], queries=["compare aligned temporal event sequences recurring patterns", "event timeline detail on demand common time reference"],
                task_tags=["compare_temporal_patterns", "inspect_event_details"], data_shapes=["event_table", "temporal"],
                mechanisms=["time_alignment", "detail_on_demand"], exclude_challenge_groups=["2026/MC2"], exclude_years=[2026])
    args.out.mkdir(parents=True, exist_ok=True)
    for name, value in (("view.json", rows), ("brief.json", brief), ("task.json", task)):
        (args.out / name).write_text(json.dumps(value, ensure_ascii=False, indent=2))
    print(json.dumps(dict(rows=len(rows), episodes=len(groups), finding=brief["finding"], source_sha256=digest), ensure_ascii=False))


if __name__ == "__main__":
    main()
