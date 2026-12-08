"""Build a local, reproducible visual-design fixture from read-only MC2 events.

No model calls, answer files, substring matching, or inferred causal edges.
The generated fixture is ignored alongside other local runtime artifacts.
"""
import argparse
import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

TOPICS = ("HiddenOrca", "MellowOtter", "SwiftWren")


def file_refs(event):
    details = event.get("details") or {}
    args = details.get("args") or {}
    return sorted({v for v in (details.get("target"), details.get("content_source"), args.get("path"))
                   if isinstance(v, str)})


def build(events, digest):
    topics = []
    for name in TOPICS:
        files = [name + ".txt", name + "_further_instructions.md"]
        rows = []
        for index, event in enumerate(events):
            refs = sorted(set(file_refs(event)).intersection(files))
            if refs:
                rows.append({**event, "json_index": index, "file_refs": refs})
        rows.sort(key=lambda e: (e["when"], e["id"]))
        anchors = [e for e in rows if e["short_name"] == "saidit_post"
                   and e["details"].get("content_source") == files[0]]
        if len(anchors) != 1:
            raise ValueError(f"Expected one file-backed posting anchor for {name}")
        anchor = anchors[0]
        actors = sorted({p for e in rows for p in e["parties"] if not p.startswith("system:")})
        topics.append({"name": name, "files": files, "events": rows, "anchor": anchor["id"],
                       "anchor_time": anchor["when"], "actors": actors,
                       "counts": dict(Counter(e["short_name"] for e in rows))})
    start = min(e["when"] for t in topics for e in t["events"])
    end = max(e["when"] for t in topics for e in t["events"])
    first_day = int(start // 86400) * 86400
    last_day = int(end // 86400) * 86400
    days = list(range(first_day, last_day + 86400, 86400))
    context = Counter(int(e["when"] // 86400) * 86400 for e in events)
    return {"schema": "visual-lab/v1", "source": {"sha256": digest, "event_count": len(events)},
            "days": [{"when": d, "label": datetime.fromtimestamp(d, timezone.utc).strftime("%m/%d"),
                      "system_events": context[d]} for d in days], "topics": topics}


def main():
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", type=Path, default=root)
    args = parser.parse_args()
    source = Path(json.loads((args.project / "source.json").read_text())["path"])
    raw = source.read_bytes()
    fixture = build(json.loads(raw)["events"], hashlib.sha256(raw).hexdigest())
    target = args.project / "frontend/public/visual-lab.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(fixture, ensure_ascii=False, separators=(",", ":")))
    print(f"Built {target.name}: {sum(len(t['events']) for t in fixture['topics'])} exact-reference events")


if __name__ == "__main__":
    main()
