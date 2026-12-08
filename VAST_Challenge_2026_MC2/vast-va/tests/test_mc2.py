import copy
import hashlib
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from vast_va.mc2 import ANCHOR_ID, MC2Error, MC2Store

WHEN = 2410168875.0


def event(event_id, when=WHEN, parties=None, details=None, short_name="sent"):
    return {
        "id": event_id,
        "when": when,
        "short_name": short_name,
        "parties": [] if parties is None else parties,
        "details": details,
    }


@pytest.fixture
def document():
    return {
        "description": "Original source metadata",
        "events": [
            event(9, WHEN + 10, ["system:saidit"]),
            event(3, WHEN, ["person:john_windward"], {"target": "SwiftWren.txt"}),
            event(
                ANCHOR_ID,
                WHEN,
                ["Agent/person:john_windward", "system:saidit"],
                {"forum": "general", "content_source": "SwiftWren.txt"},
                "saidit_post",
            ),
            event(2, WHEN - 10, ["Agent/person:john_windward"]),
            event(4, WHEN, details={"target": "SwiftWren.txt", "content_source": "SwiftWren.txt"}),
            event(5, WHEN, ["system:saidit"], {"target": "/folder/SwiftWren.txt"}),
            event(6, WHEN, details={"nested": {"target": "SwiftWren.txt"}}),
            event(7, WHEN, ["person:john_windward_extra"], {"content_source": "swiftwren.txt"}),
            event(8, WHEN, details={"content_source": "SwiftWren.txt"}, short_name="post_saidit"),
            event(1, WHEN - 11, ["person:john_windward"]),
        ],
    }


def write_source(path, document):
    path.write_bytes(json.dumps(document, ensure_ascii=False).encode("utf-8"))
    return path


@pytest.fixture
def source(tmp_path, document):
    return write_source(tmp_path / "MC2 data.json", document)


@pytest.fixture
def store(tmp_path, source):
    return MC2Store(tmp_path)


@pytest.fixture
def client(tmp_path, source):
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from vast_va.mc2_api import create_mc2_router

    app = FastAPI()
    app.include_router(create_mc2_router(tmp_path))
    with TestClient(app) as client:
        yield client


def test_config_contains_exact_anchor_source_identity_and_defaults(store, source, document):
    result = store.config()
    assert result == {
        "source": {
            "path": str(source.resolve()),
            "sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
            "event_count": 10,
        },
        "anchor": {"event": document["events"][2], "json_index": 2},
        "defaults": {"start": WHEN - 86400, "end": WHEN + 3600},
    }


def test_related_rules_counts_closed_window_and_sort_order(store):
    result = store.events(WHEN - 10, WHEN + 10)
    assert [row["id"] for row in result["events"]] == [2, 3, 4, 8, ANCHOR_ID]
    assert result["window_count"] == 9
    assert result["related_count"] == 5
    assert result["start"] == WHEN - 10
    assert result["end"] == WHEN + 10
    assert result["mode"] == "related"
    rows = {row["id"]: row for row in result["events"]}
    assert rows[2]["match_reasons"] == [
        "actor_participation: parties contains Agent/person:john_windward"
    ]
    assert rows[3]["match_reasons"] == [
        "actor_participation: parties contains person:john_windward",
        "explicit_file_reference: details.target=SwiftWren.txt",
    ]
    assert rows[4]["match_reasons"] == [
        "explicit_file_reference: details.target=SwiftWren.txt",
        "explicit_file_reference: details.content_source=SwiftWren.txt",
    ]
    assert rows[ANCHOR_ID]["match_reasons"] == [
        "anchor_event: id=373902",
        "actor_participation: parties contains Agent/person:john_windward",
        "explicit_file_reference: details.content_source=SwiftWren.txt",
    ]
    assert rows[8]["short_name"] == "post_saidit"
    assert rows[ANCHOR_ID]["short_name"] == "saidit_post"


def test_all_mode_keeps_unrelated_events_and_matching_reasons(store):
    all_result = store.events(WHEN - 10, WHEN + 10, "all")
    related_result = store.events(WHEN - 10, WHEN + 10, "related")
    assert [row["id"] for row in all_result["events"]] == [2, 3, 4, 5, 6, 7, 8, ANCHOR_ID, 9]
    assert all_result["window_count"] == 9
    assert all_result["related_count"] == 5
    assert all_result["source"] == store.config()["source"]
    assert [row for row in all_result["events"] if row["match_reasons"]] == related_result["events"]
    for row in all_result["events"]:
        if row["id"] in (5, 6, 7, 9):
            assert row["match_reasons"] == []


def test_zero_width_empty_and_anchor_excluding_windows(store):
    assert store.events(WHEN, WHEN)["window_count"] == 7
    assert store.events(WHEN + 10, WHEN + 10)["events"] == []
    all_result = store.events(WHEN + 10, WHEN + 10, "all")
    assert [row["id"] for row in all_result["events"]] == [9]
    empty = store.events(WHEN + 11, WHEN + 12, "all")
    assert empty["events"] == []
    assert empty["related_count"] == empty["window_count"] == 0
    assert store.config()["anchor"]["event"]["id"] == ANCHOR_ID


def test_details_preserve_complete_raw_values_indices_and_hash(store, source, document):
    original = source.read_bytes()
    document["events"][0]["extra"] = {"text": "<script>not executable</script>", "unicode": "原文"}
    document["events"][0]["details"] = None
    write_source(source, document)
    for index, raw in enumerate(document["events"]):
        detail = store.event(raw["id"])
        assert detail["event"] == raw
        assert detail["json_index"] == index
        assert detail["source"] == store.config()["source"]
        assert detail["match_reasons"] == next(
            row["match_reasons"]
            for row in store.events(raw["when"], raw["when"], "all")["events"]
            if row["id"] == raw["id"]
        )
    assert source.read_bytes() != original  # Only this test's explicit edit changed it.
    unchanged = source.read_bytes()
    store.config()
    store.events(WHEN, WHEN)
    store.event(9)
    assert source.read_bytes() == unchanged


@pytest.mark.parametrize("details", [None, [], "SwiftWren.txt", 1, True])
def test_nonobject_details_are_preserved_without_matching(store, source, document, details):
    document["events"][0]["details"] = details
    write_source(source, document)
    detail = store.event(9)
    assert detail["event"]["details"] == details
    assert detail["match_reasons"] == []


def test_missing_details_and_both_actor_identifiers_are_not_normalized(store, source, document):
    raw = document["events"][0]
    del raw["details"]
    raw["parties"] = ["person:john_windward", "Agent/person:john_windward"]
    write_source(source, document)
    detail = store.event(9)
    assert detail["event"] == raw
    assert len(detail["match_reasons"]) == 2
    assert detail["match_reasons"][0] != detail["match_reasons"][1]


def test_returned_values_cannot_mutate_cached_evidence(store, document):
    config = store.config()
    config["source"]["sha256"] = "tampered"
    config["anchor"]["event"]["details"]["content_source"] = "tampered"
    detail = store.event(ANCHOR_ID)
    detail["event"]["parties"].clear()
    rows = store.events(WHEN, WHEN)["events"]
    rows[0]["parties"].clear()
    assert store.event(ANCHOR_ID)["event"] == document["events"][2]
    assert store.event(3)["event"] == document["events"][1]


@pytest.mark.parametrize("absolute", [False, True])
def test_configured_source_path_overrides_fallback(tmp_path, source, document, absolute):
    custom = write_source(tmp_path / "external.json", document)
    config = tmp_path / "source.json"
    config.write_text(json.dumps({"path": str(custom) if absolute else "external.json"}))
    assert MC2Store(tmp_path).config()["source"]["path"] == str(custom)
    assert source.exists()


def test_missing_source_returns_instructions_without_creating_files(tmp_path):
    with pytest.raises(MC2Error) as error:
        MC2Store(tmp_path).config()
    assert error.value.status == 404
    assert "source.json" in str(error.value)
    assert "MC2 data.json" in str(error.value)
    assert "project-relative" in str(error.value)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    "content", ["{", "[]", "{}", '{"path":null}', '{"path":""}', '{"path":12}']
)
def test_invalid_configuration_does_not_silently_use_fallback(tmp_path, source, content):
    config = tmp_path / "source.json"
    config.write_text(content)
    with pytest.raises(MC2Error) as error:
        MC2Store(tmp_path).config()
    assert error.value.status == 422
    assert "source.json" in str(error.value)


@pytest.mark.parametrize(
    "mutate,fragment",
    [
        (lambda d: d.update(events={}), "events array"),
        (lambda d: d.update(events=[]), "missing fixed anchor"),
        (lambda d: d["events"].append(copy.deepcopy(d["events"][0])), "duplicates id 9"),
        (lambda d: d["events"].append(None), "event object"),
        (lambda d: d["events"][0].update(id=True), "integer id"),
        (lambda d: d["events"][0].update(id="9"), "integer id"),
        (lambda d: d["events"][0].update(id=9.0), "integer id"),
        (lambda d: d["events"][0].pop("id"), "integer id"),
        (lambda d: d["events"][0].update(when="123"), "finite Unix timestamp"),
        (lambda d: d["events"][0].update(when=True), "finite Unix timestamp"),
        (lambda d: d["events"][0].update(when=None), "finite Unix timestamp"),
        (lambda d: d["events"][0].update(short_name=None), "short_name"),
        (lambda d: d["events"][0].update(parties=None), "parties"),
        (lambda d: d["events"][0].update(parties=[1]), "parties"),
    ],
)
def test_invalid_events_rejected_without_dropping_rows(source, document, mutate, fragment):
    mutate(document)
    write_source(source, document)
    with pytest.raises(MC2Error, match=fragment):
        MC2Store(source.parent).config()


@pytest.mark.parametrize(
    "content",
    [
        b"not JSON",
        b"\xff\xfe\xfd",
        b"[]",
        b'{"events":[],"events":[]}',
        b'{"events":[],"extra":NaN}',
        b'{"events":[],"extra":Infinity}',
        b'{"events":[],"extra":1e999}',
        b'{"events":[{"id":1,"id":2}]}',
    ],
)
def test_malformed_or_ambiguous_json_is_useful_error(source, content):
    source.write_bytes(content)
    with pytest.raises(MC2Error) as error:
        MC2Store(source.parent).config()
    assert error.value.status == 422
    assert str(source) in str(error.value)


@pytest.mark.parametrize(
    "start,end,mode",
    [
        (float("nan"), WHEN, "all"),
        (WHEN, float("inf"), "all"),
        (float("-inf"), WHEN, "all"),
        (WHEN + 1, WHEN, "all"),
        (WHEN, WHEN, "other"),
        (WHEN, WHEN, "ALL"),
        (True, WHEN, "all"),
        ("1", WHEN, "all"),
    ],
)
def test_invalid_windows_and_modes_are_rejected(store, start, end, mode):
    with pytest.raises(MC2Error) as error:
        store.events(start, end, mode)
    assert error.value.status == 422


def test_cache_reuses_parsed_data_and_invalidates_on_stat_change(
    store, source, document, monkeypatch
):
    import vast_va.mc2 as module

    original = module._parse_json
    calls = []

    def parse(data, path):
        calls.append(path)
        return original(data, path)

    monkeypatch.setattr(module, "_parse_json", parse)
    first_hash = store.config()["source"]["sha256"]
    store.events(WHEN, WHEN)
    store.event(ANCHOR_ID)
    assert calls == [source]
    old_stat = source.stat()
    document["events"][0]["short_name"] = "edit"  # Same byte length as 'sent'.
    write_source(source, document)
    os.utime(str(source), ns=(old_stat.st_atime_ns, old_stat.st_mtime_ns))
    second = store.event(9)
    assert second["event"]["short_name"] == "edit"
    assert second["source"]["sha256"] != first_hash
    assert second["source"]["sha256"] == hashlib.sha256(source.read_bytes()).hexdigest()
    assert calls == [source, source]
    replacement = source.with_name("replacement.json")
    replacement.write_bytes(source.read_bytes() + b" ")
    replacement.replace(source)
    assert store.config()["source"]["sha256"] == hashlib.sha256(source.read_bytes()).hexdigest()


def test_invalid_or_deleted_replacement_never_serves_stale_cache(store, source):
    store.config()
    original = source.read_bytes()
    source.write_bytes(b"invalid")
    with pytest.raises(MC2Error):
        store.config()
    source.unlink()
    with pytest.raises(MC2Error) as error:
        store.events(WHEN, WHEN)
    assert error.value.status == 404
    source.write_bytes(original)
    assert store.config()["source"]["event_count"] == 10


def test_config_changes_are_seen_by_same_store(store, source, document, tmp_path):
    store.config()
    custom = write_source(tmp_path / "custom.json", document)
    config = tmp_path / "source.json"
    config.write_text(json.dumps({"path": "custom.json"}))
    assert store.config()["source"]["path"] == str(custom)
    config.unlink()
    assert store.config()["source"]["path"] == str(source)


def test_parallel_queries_share_one_consistent_source(store):
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(lambda _: store.events(WHEN - 10, WHEN + 10), range(8)))
    assert all(result == results[0] for result in results)


def test_optional_expected_hash_protects_list_and_detail(store, source):
    expected = store.config()["source"]["sha256"]
    assert store.events(WHEN, WHEN, source_sha256=expected)["source"]["sha256"] == expected
    assert store.event(9, expected)["source"]["sha256"] == expected
    source.write_bytes(source.read_bytes() + b"\n")
    for call in [
        lambda: store.events(WHEN, WHEN, source_sha256=expected),
        lambda: store.event(9, expected),
    ]:
        with pytest.raises(MC2Error) as error:
            call()
        assert error.value.status == 409
        assert "/api/mc2/config" in str(error.value)


def test_api_success_contract_and_defaults(client, document):
    config = client.get("/api/mc2/config")
    assert config.status_code == 200
    body = config.json()
    assert body["anchor"]["event"] == document["events"][2]
    params = {"start": WHEN - 10, "end": WHEN + 10, "source_sha256": body["source"]["sha256"]}
    related = client.get("/api/mc2/events", params=params)
    assert related.status_code == 200
    assert related.json()["mode"] == "related"
    assert related.json()["related_count"] == 5
    assert related.json()["source"] == body["source"]
    all_events = client.get("/api/mc2/events", params=dict(params, mode="all"))
    assert all_events.status_code == 200
    assert len(all_events.json()["events"]) == 9
    detail = client.get(
        "/api/mc2/events/373902", params={"source_sha256": body["source"]["sha256"]}
    )
    assert detail.status_code == 200
    assert detail.json()["event"] == document["events"][2]
    assert detail.json()["json_index"] == 2
    assert detail.json()["source"] == body["source"]


@pytest.mark.parametrize(
    "params",
    [
        {},
        {"start": WHEN},
        {"start": "bad", "end": WHEN},
        {"start": "nan", "end": WHEN},
        {"start": WHEN, "end": "inf"},
        {"start": "-inf", "end": WHEN},
        {"start": WHEN + 1, "end": WHEN},
        {"start": WHEN, "end": WHEN, "mode": "bad"},
    ],
)
def test_api_invalid_query_is_422_not_500(client, params):
    response = client.get("/api/mc2/events", params=params)
    assert response.status_code == 422
    assert response.json()["detail"]


def test_api_unknown_and_invalid_ids(client):
    assert client.get("/api/mc2/events/not-an-id").status_code == 422
    response = client.get("/api/mc2/events/999999")
    assert response.status_code == 404
    assert "999999" in response.json()["detail"]["message"]


def test_api_source_conflict_and_malformed_source_errors(client, source):
    expected = client.get("/api/mc2/config").json()["source"]["sha256"]
    source.write_bytes(source.read_bytes() + b" ")
    assert (
        client.get(
            "/api/mc2/events",
            params={
                "start": WHEN,
                "end": WHEN,
                "source_sha256": expected,
            },
        ).status_code
        == 409
    )
    assert client.get("/api/mc2/events/9", params={"source_sha256": expected}).status_code == 409
    source.write_bytes(b"invalid")
    response = client.get("/api/mc2/config")
    assert response.status_code == 422
    assert "Invalid MC2 JSON" in response.json()["detail"]["message"]
    source.unlink()
    response = client.get("/api/mc2/config")
    assert response.status_code == 404
    assert "source.json" in response.json()["detail"]["message"]


def test_api_does_not_use_request_path_or_write_files(client, tmp_path, source):
    original = source.read_bytes()
    before = set(tmp_path.rglob("*"))
    response = client.get("/api/mc2/config", params={"path": "/etc/passwd"})
    assert response.status_code == 200
    assert response.json()["source"]["path"] == str(source)
    assert client.get("/api/mc2/source").status_code == 404
    assert client.post("/api/mc2/config", json={"path": "/etc/passwd"}).status_code == 405
    assert source.read_bytes() == original
    assert set(tmp_path.rglob("*")) == before
