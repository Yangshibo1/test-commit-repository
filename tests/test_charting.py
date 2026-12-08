import copy
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from agentvast.charting.data import ChartError, parse_dataset
from agentvast.charting.spec import check_spec
from agentvast.charting.store import ChartStore
from agentvast.chart_cli import main

CSV = "product,sales,profit,date,region\nA,120,30,2026-01-01,North\nB,80,16,2026-02-01,South\nC,150,45,2026-03-01,North\n"


@pytest.fixture
def store(tmp_path):
    return ChartStore(tmp_path)


def register(store):
    return store.register("sales.csv", CSV)


def create(store):
    d = register(store)
    spec = store.template(d["dataset_id"], "bar", "product", "sales", title="产品销售额")
    return store.create(d["dataset_id"], "比较产品销售额", spec), d


def test_csv_profiles_real_values_and_preserves_identifiers():
    rows, profile = parse_dataset("x.csv", "customer_id,value\n001,10\n002,\n003,20\n")
    assert rows[0]["customer_id"] == "001"
    assert rows[1]["value"] is None
    assert profile["fields"][1]["mean"] == 15
    assert profile["fields"][1]["missing_count"] == 1
    assert profile["statistics_scope"] == "full_dataset"
    assert [r["__row_id"] for r in rows] == ["row_1", "row_2", "row_3"]


@pytest.mark.parametrize(
    "name,content",
    [
        ("x.csv", "a,a\n1,2"),
        ("x.csv", "a,b\n1"),
        ("x.json", "[]"),
        ("x.json", '[{"a":NaN}]'),
        ("x.json", '[{"a":{"b":1}}]'),
        ("x.json", '[{"__row_id":"fake"}]'),
        ("x.txt", "hello"),
    ],
)
def test_bad_or_ambiguous_data_is_rejected(name, content):
    with pytest.raises(ChartError):
        parse_dataset(name, content)


def test_dataset_snapshots_are_immutable_and_duplicate_registration_is_stable(store):
    a = register(store)
    b = register(store)
    assert a == b
    c = store.register("sales.csv", CSV.replace("120", "121"))
    assert a["dataset_id"] != c["dataset_id"]
    assert store.dataset(a["dataset_id"], True)["rows"][0]["sales"] == 120


def test_concurrent_registration_returns_one_complete_dataset(store):
    with ThreadPoolExecutor(4) as pool:
        records = list(pool.map(lambda _: register(store), range(4)))
    assert all(record == records[0] for record in records)
    assert len(store.datasets()) == 1
    folder = store.root / "datasets" / records[0]["dataset_id"]
    assert len(json.loads((folder / "data.json").read_text())) == 3


def test_publication_keeps_exported_document_and_history_in_sync(store):
    c, _ = create(store)
    published = store.publish(c["chart_id"], 1)
    assert published["status"] == "published"
    exported = json.loads(store.asset(c["chart_id"], 1, "document.json").read_text())
    assert exported["status"] == "published"
    assert store.history(c["chart_id"])[0]["status"] == "published"
    store.revise(c["chart_id"], 1, "after-publish", {"goal": "继续修改"})
    assert store.get(c["chart_id"], 1)["spec"] == published["spec"]
    assert store.get(c["chart_id"])["status"] == "draft"


@pytest.mark.parametrize(
    "mutation",
    [
        lambda s: s.update(data={"url": "https://example.com/fake.csv"}),
        lambda s: s.update(datasets={"chart_data": [{"sales": 999}]}),
        lambda s: s.update(config={"font": "Random"}),
        lambda s: s.update(transform=[{"calculate": "999", "as": "sales"}]),
        lambda s: s["encoding"]["y"].update(field="invented"),
        lambda s: s["encoding"]["y"].update(field="product"),
        lambda s: s["encoding"]["y"].update(sort={"field": "missing"}),
        lambda s: s["encoding"]["y"].update(aggregate=["sum"]),
        lambda s: s.update(mark=["bar"]),
    ],
)
def test_invalid_fields_fabricated_data_and_theme_bypasses_are_reported(store, mutation):
    d = register(store)
    data = store.dataset(d["dataset_id"], True)
    spec = store.template(d["dataset_id"], "bar", "product", "sales")
    mutation(spec)
    result = check_spec(spec, data["rows"], data["profile"], ["tooltip"])
    assert not result["valid"] and result["errors"]
    assert not store.charts()


@pytest.mark.parametrize(
    "kind,x,y,color",
    [
        ("bar", "product", "sales", None),
        ("line", "date", "sales", "region"),
        ("scatter", "sales", "profit", "region"),
        ("heatmap", "product", "region", "sales"),
    ],
)
def test_four_templates_use_real_compiler_and_produce_exportable_previews(store, kind, x, y, color):
    d = register(store)
    spec = store.template(d["dataset_id"], kind, x, y, color, title="真实预览 " + kind)
    c = store.create(d["dataset_id"], "解释数据", spec)
    png = store.asset(c["chart_id"], 1, "preview.png").read_bytes()
    svg = store.asset(c["chart_id"], 1, "preview.svg").read_text()
    assert png.startswith(b"\x89PNG\r\n\x1a\n")
    assert "真实预览" in svg and "<svg" in svg
    assert c["quality"]["valid"] and c["quality"]["visual_review"] == "not_performed"
    assert c["effective_spec"]["datasets"]["chart_data"][0]["sales"] == 120
    assert c["effective_spec"]["config"]["background"] == "#ffffff"
    assert c["effective_spec"]["data"] == {"name": "chart_data"}


def test_manual_edits_create_versions_and_agent_preserves_pinned_style_and_title(store):
    c, d = create(store)
    second = store.revise(
        c["chart_id"],
        1,
        "human1",
        {"overrides": {"accent_color": "#ff6600", "font_size": 16, "title": "人工标题"}},
        "human",
    )
    spec = copy.deepcopy(second["spec"])
    spec["title"] = "Agent 试图替换标题"
    spec["encoding"]["x"]["sort"] = "-y"
    third = store.revise(c["chart_id"], 2, "agent1", {"spec": spec}, "agent")
    assert third["revision"] == 3 and third["title"] == "人工标题"
    assert third["effective_spec"]["config"]["mark"]["color"] == "#ff6600"
    assert store.get(c["chart_id"], 1)["title"] == "产品销售额"
    assert len(store.history(c["chart_id"])) == 3
    assert store.revise(c["chart_id"], 2, "agent1", {"spec": spec}, "agent")["revision"] == 3
    with pytest.raises(ChartError):
        store.revise(c["chart_id"], 3, "agent2", {"overrides": {"title": None}}, "agent")
    fourth = store.revise(c["chart_id"], 3, "human2", {"overrides": {"title": None}}, "human")
    assert "title" not in fourth["human_overrides"]


def test_stale_revision_does_not_overwrite_someone_elses_change(store):
    c, _ = create(store)
    store.revise(c["chart_id"], 1, "first", {"goal": "新目标"})
    with pytest.raises(ChartError) as e:
        store.revise(c["chart_id"], 1, "stale", {"goal": "旧快照覆盖"})
    assert e.value.status == 409
    assert store.get(c["chart_id"])["goal"] == "新目标"


def test_parallel_requests_only_commit_one_new_revision(store):
    c, _ = create(store)

    def update(request):
        try:
            return store.revise(c["chart_id"], 1, request, {"goal": request})["revision"]
        except ChartError as e:
            return e.status

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(update, ["a", "b"]))
    assert sorted(results) == [2, 409]
    assert len(store.history(c["chart_id"])) == 2


def test_same_concurrent_request_is_idempotent(store):
    c, _ = create(store)
    with ThreadPoolExecutor(2) as pool:
        results = list(
            pool.map(
                lambda _: store.revise(c["chart_id"], 1, "same", {"goal": "一次修改"})["revision"],
                [0, 1],
            )
        )
    assert results == [2, 2]
    assert len(store.history(c["chart_id"])) == 2


def test_category_colors_stay_stable_when_data_order_changes(store):
    d = register(store)
    spec = store.template(d["dataset_id"], "bar", "product", "sales", "region")
    first = store.create(d["dataset_id"], "颜色稳定", spec)
    d2 = store.register(
        "reordered.csv", "\n".join([CSV.splitlines()[0], *reversed(CSV.splitlines()[1:])]) + "\n"
    )
    second = store.create(d2["dataset_id"], "颜色稳定", spec)
    scales = [d["effective_spec"]["encoding"]["color"]["scale"] for d in (first, second)]
    assert dict(zip(scales[0]["domain"], scales[0]["range"])) == dict(
        zip(scales[1]["domain"], scales[1]["range"])
    )


def test_cli_creates_chart_and_returns_real_readable_artifact_paths(tmp_path, capsys):
    source = tmp_path / "source.csv"
    source.write_text(CSV)
    args = ["--project", str(tmp_path)]
    assert main(args + ["dataset.register", "--file", str(source)]) == 0
    data = json.loads(capsys.readouterr().out)
    store = ChartStore(tmp_path)
    payload = {
        "dataset_id": data["dataset_id"],
        "goal": "CLI 创建图表",
        "spec": store.template(data["dataset_id"], "bar", "product", "sales"),
    }
    request = tmp_path / "request.json"
    request.write_text(json.dumps(payload))
    assert main(args + ["chart.create", "--payload-file", str(request)]) == 0
    chart = json.loads(capsys.readouterr().out)
    assert Path(chart["preview_png"]).is_file()
    assert chart["author"] == "agent"


def test_chart_api_preview_update_and_assets_are_version_bound(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from agentvast.web_server import create_app

    monkeypatch.setenv("AGENTVAST_OBSERVER_ROOT", str(tmp_path / "observations"))
    client = TestClient(create_app(tmp_path))
    d = client.post("/api/charting/datasets", json={"filename": "sales.csv", "content": CSV}).json()
    body = {
        "dataset_id": d["dataset_id"],
        "kind": "bar",
        "x": "product",
        "y": "sales",
        "title": "接口图表",
    }
    spec = client.post("/api/charting/template", json=body).json()["spec"]
    result = client.post(
        "/api/charting/charts",
        json={"dataset_id": d["dataset_id"], "goal": "比较销售额", "spec": spec},
    )
    assert result.status_code == 200, result.text
    c = result.json()
    assert c["author"] == "human"
    png = client.get(f"/api/charting/charts/{c['chart_id']}/assets/1/preview.png")
    assert png.status_code == 200 and png.content.startswith(b"\x89PNG")
    assert (
        client.get(f"/api/charting/charts/{c['chart_id']}/assets/1/not-a-file").status_code == 404
    )
    response = client.patch(
        f"/api/charting/charts/{c['chart_id']}",
        json={
            "base_revision": 1,
            "request_id": "edit",
            "changes": {"overrides": {"accent_color": "#ff0000"}},
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["revision"] == 2
    assert (
        client.patch(
            f"/api/charting/charts/{c['chart_id']}",
            json={"base_revision": 1, "request_id": "stale", "changes": {"goal": "old"}},
        ).status_code
        == 409
    )
    assert (
        client.post(
            "/api/charting/validate",
            json={
                "dataset_id": d["dataset_id"],
                "goal": "bad",
                "spec": {**spec, "data": {"url": "https://example.com"}},
            },
        ).status_code
        == 422
    )
    prompt = client.post(
        "/api/charting/agent-feedback",
        json={
            "dataset_id": d["dataset_id"],
            "chart_id": c["chart_id"],
            "content": "比较销售额并修正图表",
        },
    )
    assert prompt.status_code == 200, prompt.text
    assert not prompt.json()["delivery"]["can_send"]
    assert "dataset.inspect" in prompt.json()["feedback"]["prompt"]
    assert "vega_lite_charting" in client.get("/api/health").json()["capabilities"]
