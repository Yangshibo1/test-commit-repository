import base64
import copy
import json
import re
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .data import ChartError, parse_dataset, digest, dump
from .spec import actual_field, check_spec, template_spec
from .render import render_spec

PALETTE = ["#2563eb", "#0f766e", "#c05621", "#7c3aed", "#b91c1c", "#0369a1", "#a16207", "#be185d"]


def now():
    return datetime.now(timezone.utc).isoformat()


class ChartStore:
    def __init__(self, project, root=None):
        self.project = Path(project).expanduser().resolve()
        self.root = Path(root) if root else self.project / ".agentvast/charting"
        self.root.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS datasets(id TEXT PRIMARY KEY,body TEXT NOT NULL,rows_json TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS charts(id TEXT PRIMARY KEY,revision INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS revisions(chart_id TEXT,revision INTEGER,body TEXT NOT NULL,request_id TEXT,request_hash TEXT,PRIMARY KEY(chart_id,revision),UNIQUE(chart_id,request_id));
            CREATE TABLE IF NOT EXISTS colors(field TEXT,value TEXT,color TEXT,PRIMARY KEY(field,value));
            """)

    def connect(self):
        db = sqlite3.connect(str(self.root / "charting.sqlite3"), timeout=15)
        db.row_factory = sqlite3.Row
        return db

    def register(self, filename, content, provenance=None):
        rows, profile = parse_dataset(filename, content)
        value_hash = digest(rows)
        dataset_id = "data_" + value_hash[:20]
        item = {
            "dataset_id": dataset_id,
            "version": value_hash[:12],
            "hash": value_hash,
            "name": Path(filename).name,
            "profile": profile,
            "created_at": now(),
            "provenance": provenance or {},
        }
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute("SELECT body FROM datasets WHERE id=?", (dataset_id,)).fetchone()
            if existing:
                return json.loads(existing[0])
            folder = self.root / "datasets" / dataset_id
            folder.mkdir(exist_ok=True, parents=True)
            (folder / "data.json").write_text(dump(rows), encoding="utf-8")
            (folder / "profile.json").write_text(dump(item), encoding="utf-8")
            db.execute("INSERT INTO datasets VALUES(?,?,?)", (dataset_id, dump(item), dump(rows)))
        return item

    def dataset(self, dataset_id, with_rows=False):
        with self.connect() as db:
            row = db.execute("SELECT * FROM datasets WHERE id=?", (dataset_id,)).fetchone()
        if not row:
            raise ChartError("数据集不存在", 404)
        item = json.loads(row["body"])
        if with_rows:
            item["rows"] = json.loads(row["rows_json"])
        return item

    def datasets(self):
        with self.connect() as db:
            return [
                json.loads(r[0])
                for r in db.execute("SELECT body FROM datasets ORDER BY rowid DESC")
            ]

    def charts(self):
        with self.connect() as db:
            records = db.execute(
                "SELECT r.body FROM revisions r JOIN charts c ON c.id=r.chart_id AND c.revision=r.revision ORDER BY r.rowid DESC"
            ).fetchall()
        return [
            {
                key: doc.get(key)
                for key in (
                    "chart_id",
                    "revision",
                    "title",
                    "goal",
                    "dataset_id",
                    "status",
                    "updated_at",
                    "author",
                    "quality",
                )
            }
            for doc in [json.loads(r[0]) for r in records]
        ]

    def get(self, chart_id, revision=None, effective=True):
        with self.connect() as db:
            if revision is None:
                row = db.execute("SELECT revision FROM charts WHERE id=?", (chart_id,)).fetchone()
                if not row:
                    raise ChartError("图表不存在", 404)
                revision = row[0]
            row = db.execute(
                "SELECT body FROM revisions WHERE chart_id=? AND revision=?", (chart_id, revision)
            ).fetchone()
        if not row:
            raise ChartError("图表版本不存在", 404)
        doc = json.loads(row[0])
        if effective:
            path = self.asset(chart_id, revision, "effective.vl.json")
            doc["effective_spec"] = json.loads(path.read_text(encoding="utf-8"))
        return doc

    def history(self, chart_id):
        with self.connect() as db:
            rows = db.execute(
                "SELECT body FROM revisions WHERE chart_id=? ORDER BY revision DESC", (chart_id,)
            ).fetchall()
        return [
            {
                k: d.get(k)
                for k in ("revision", "author", "updated_at", "change_note", "status", "title")
            }
            for d in (json.loads(r[0]) for r in rows)
        ]

    def color_options(self, spec, rows):
        color = spec.get("encoding", {}).get("color", {})
        if (
            not isinstance(color, dict)
            or color.get("type") not in ("nominal", "ordinal")
            or not color.get("field")
        ):
            return {}
        field = actual_field(color["field"])
        values = list(dict.fromkeys(dump(r[field]) for r in rows if r.get(field) is not None))
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            count = db.execute("SELECT count(*) FROM colors WHERE field=?", (field,)).fetchone()[0]
            for value in values:
                if not db.execute(
                    "SELECT 1 FROM colors WHERE field=? AND value=?", (field, value)
                ).fetchone():
                    db.execute(
                        "INSERT INTO colors VALUES(?,?,?)",
                        (field, value, PALETTE[count % len(PALETTE)]),
                    )
                    count += 1
            colors = {
                r[0]: r[1]
                for r in db.execute("SELECT value,color FROM colors WHERE field=?", (field,))
            }
        return {
            "color_domain": [json.loads(v) for v in values],
            "color_range": [colors[v] for v in values],
        }

    def prepare(self, dataset_id, spec, interactions=None, overrides=None):
        if not isinstance(spec, dict) or len(dump(spec)) > 100000:
            raise ChartError("spec 须为不超过 100,000 字符的 JSON 对象")
        data = self.dataset(dataset_id, True)
        interactions = interactions if interactions is not None else ["tooltip"]
        validation = check_spec(spec, data["rows"], data["profile"], interactions)
        if not validation["valid"]:
            raise ChartError("图表规范需要修正", 422, {"validation": validation})
        options = {
            "interactions": interactions,
            "overrides": overrides or {},
            **self.color_options(spec, data["rows"]),
        }
        result = render_spec(spec, data["rows"], data["profile"], options)
        validation["warnings"] += result["warnings"]
        return data, result, validation

    def template(self, dataset_id, kind, x, y, color=None, title="", aggregate=None):
        fields = {f["name"]: f for f in self.dataset(dataset_id)["profile"]["fields"]}
        if x not in fields or y not in fields or color and color not in fields:
            raise ChartError("请先选择有效的字段")
        return template_spec(kind, fields[x], fields[y], fields.get(color), title, aggregate)

    def create(
        self,
        dataset_id,
        goal,
        spec,
        design=None,
        interactions=None,
        provenance=None,
        author="agent",
    ):
        if not isinstance(goal, str) or not goal.strip() or len(goal) > 6000:
            raise ChartError("请填写图表要回答的问题")
        data, result, quality = self.prepare(dataset_id, spec, interactions)
        chart_id = "chart_" + uuid.uuid4().hex[:20]
        doc = {
            "schema_version": "chart-document/1.0",
            "chart_id": chart_id,
            "revision": 1,
            "dataset_id": dataset_id,
            "data_ref": {k: data[k] for k in ("dataset_id", "version", "hash")},
            "goal": goal.strip(),
            "design": design or {},
            "spec": copy.deepcopy(spec),
            "title": self.title(spec),
            "theme_ref": result["theme_version"],
            "human_overrides": {},
            "interactions": interactions if interactions is not None else ["tooltip"],
            "quality": quality,
            "author": author,
            "status": "draft",
            "provenance": provenance or {},
            "updated_at": now(),
            "change_note": "创建图表",
        }
        doc["render_id"] = digest(
            {"spec": result["effective_spec"], "versions": result["versions"]}
        )
        self.save_assets(doc, result)
        with self.connect() as db:
            db.execute("INSERT INTO charts VALUES(?,1)", (chart_id,))
            db.execute(
                "INSERT INTO revisions VALUES(?,?,?,?,?)", (chart_id, 1, dump(doc), None, None)
            )
        return self.get(chart_id)

    @staticmethod
    def title(spec):
        title = spec.get("title", "未命名图表")
        return title.get("text", "未命名图表") if isinstance(title, dict) else title

    def revise(self, chart_id, base_revision, request_id, changes, author="human", note="修改图表"):
        if not request_id or len(request_id) > 100:
            raise ChartError("修改须提供 request_id")
        allowed = {"spec", "goal", "interactions", "overrides", "design"}
        if set(changes) - allowed:
            raise ChartError("修改包含不支持的字段")
        request_hash = digest(
            {"changes": changes, "base_revision": base_revision, "author": author, "note": note}
        )
        with self.connect() as db:
            existing = db.execute(
                "SELECT body,request_hash FROM revisions WHERE chart_id=? AND request_id=?",
                (chart_id, request_id),
            ).fetchone()
        if existing:
            if existing["request_hash"] != request_hash:
                raise ChartError("相同请求 ID 对应了不同修改", 409)
            return self.get(chart_id, json.loads(existing["body"])["revision"])
        current = self.get(chart_id, effective=False)
        if current["revision"] != base_revision:
            raise ChartError(
                "图表已被更新，请读取最新版本后再提交",
                409,
                {"current_revision": current["revision"]},
            )
        if "overrides" in changes and not isinstance(changes["overrides"], dict):
            raise ChartError("样式覆盖须为对象")
        if "spec" in changes and not isinstance(changes["spec"], dict):
            raise ChartError("spec 须为对象")
        overrides = {
            k: v
            for k, v in {**current["human_overrides"], **changes.get("overrides", {})}.items()
            if v is not None
        }
        if changes.get("overrides") and author != "human":
            raise ChartError("Agent 须保留人工样式设置；通过修改意见与用户协商后调整")
        self.validate_overrides(overrides)
        doc = {
            **current,
            **{k: v for k, v in changes.items() if k != "overrides"},
            "revision": base_revision + 1,
            "human_overrides": overrides,
            "author": author,
            "updated_at": now(),
            "status": "draft",
            "change_note": note,
        }
        if overrides.get("title") is not None:
            doc["spec"] = {**doc["spec"], "title": overrides["title"]}
        if not isinstance(doc["goal"], str) or not doc["goal"].strip():
            raise ChartError("图表问题不能为空")
        _, result, quality = self.prepare(
            doc["dataset_id"], doc["spec"], doc["interactions"], overrides
        )
        doc.update(
            quality=quality,
            title=self.title(doc["spec"]),
            render_id=digest({"spec": result["effective_spec"], "versions": result["versions"]}),
        )
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            latest = db.execute("SELECT revision FROM charts WHERE id=?", (chart_id,)).fetchone()
            if not latest or latest[0] != base_revision:
                duplicate = db.execute(
                    "SELECT body,request_hash FROM revisions WHERE chart_id=? AND request_id=?",
                    (chart_id, request_id),
                ).fetchone()
                if duplicate and duplicate["request_hash"] == request_hash:
                    return self.get(chart_id, json.loads(duplicate["body"])["revision"])
                raise ChartError("并发修改冲突，请读取最新版本", 409)
            self.save_assets(doc, result)
            db.execute(
                "INSERT INTO revisions VALUES(?,?,?,?,?)",
                (chart_id, doc["revision"], dump(doc), request_id, request_hash),
            )
            db.execute("UPDATE charts SET revision=? WHERE id=?", (doc["revision"], chart_id))
        return self.get(chart_id)

    @staticmethod
    def validate_overrides(overrides):
        if set(overrides) - {"accent_color", "font_size", "legend_orient", "title"}:
            raise ChartError("未知样式覆盖字段")
        if "title" in overrides and (
            not isinstance(overrides["title"], str)
            or not overrides["title"].strip()
            or len(overrides["title"]) > 250
        ):
            raise ChartError("固定标题须为 1～250 字")
        if "accent_color" in overrides and not re.fullmatch(
            r"#[0-9a-fA-F]{6}", str(overrides["accent_color"])
        ):
            raise ChartError("颜色须为 #RRGGBB")
        if "font_size" in overrides and (
            isinstance(overrides["font_size"], bool)
            or not isinstance(overrides["font_size"], int)
            or not 10 <= overrides["font_size"] <= 24
        ):
            raise ChartError("字号须为 10～24 的整数")
        if overrides.get("legend_orient", "bottom") not in ("top", "bottom", "left", "right"):
            raise ChartError("图例位置无效")

    def save_assets(self, doc, result):
        folder = self.root / "charts" / doc["chart_id"] / str(doc["revision"])
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "document.json").write_text(dump(doc), encoding="utf-8")
        (folder / "effective.vl.json").write_text(dump(result["effective_spec"]), encoding="utf-8")
        (folder / "compiled.vg.json").write_text(dump(result["compiled"]), encoding="utf-8")
        (folder / "preview.svg").write_text(result["svg"], encoding="utf-8")
        (folder / "preview.png").write_bytes(base64.b64decode(result["png"]))
        (folder / "manifest.json").write_text(
            dump(
                {
                    "render_id": doc["render_id"],
                    "data_ref": doc["data_ref"],
                    "theme": doc["theme_ref"],
                    "versions": result["versions"],
                    "visual_review": "not_performed",
                }
            ),
            encoding="utf-8",
        )

    def asset(self, chart_id, revision, kind):
        if (
            not re.fullmatch(r"chart_[a-f0-9]{20}", chart_id)
            or not isinstance(revision, int)
            or revision < 1
        ):
            raise ChartError("图表版本无效", 404)
        if kind not in {
            "preview.svg",
            "preview.png",
            "effective.vl.json",
            "compiled.vg.json",
            "document.json",
            "manifest.json",
        }:
            raise ChartError("产物类型无效", 404)
        path = self.root / "charts" / chart_id / str(revision) / kind
        if not path.is_file():
            raise ChartError("图表产物不存在", 404)
        return path

    def publish(self, chart_id, revision):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT body FROM revisions WHERE chart_id=? AND revision=?", (chart_id, revision)
            ).fetchone()
            if not row:
                raise ChartError("版本不存在", 404)
            doc = json.loads(row[0])
            doc["status"] = "published"
            path = self.asset(chart_id, revision, "document.json")
            pending = path.with_suffix(".pending")
            pending.write_text(dump(doc), encoding="utf-8")
            pending.replace(path)
            db.execute(
                "UPDATE revisions SET body=? WHERE chart_id=? AND revision=?",
                (dump(doc), chart_id, revision),
            )
        return self.get(chart_id, revision)
