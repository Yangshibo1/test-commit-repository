"""Read-only source snapshots for the single-anchor MC2 evidence explorer."""

import copy
import hashlib
import json
import math
import os
import threading
from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ANCHOR_ID = 373902
ACTORS = ("person:john_windward", "Agent/person:john_windward")
CONTENT_SOURCE = "SwiftWren.txt"


class MC2Error(ValueError):
    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.status = status


def _finite_number(value: Any) -> bool:
    if type(value) not in (int, float):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON object key {!r}".format(key))
        result[key] = value
    return result


def _json_float(value):
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("non-finite JSON number {!r}".format(value))
    return number


def _json_constant(value):
    raise ValueError("invalid JSON number {!r}".format(value))


def _parse_json(data: bytes, path: Path):
    try:
        return json.loads(
            data,
            object_pairs_hook=_json_object,
            parse_float=_json_float,
            parse_constant=_json_constant,
        )
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise MC2Error("Invalid MC2 JSON at {}: {}".format(path, exc)) from exc


def match_reasons(event: Dict[str, Any]) -> List[str]:
    """Stable rule prefixes plus exact supporting field paths and values.

    Actor identifiers and the two possible file fields remain distinct. These
    reasons describe observable matches, not inferred relationships or causality.
    """
    reasons = []
    if event["id"] == ANCHOR_ID:
        reasons.append("anchor_event: id=373902")
    for actor in ACTORS:
        if actor in event["parties"]:
            reasons.append("actor_participation: parties contains " + actor)
    details = event.get("details")
    if isinstance(details, dict):
        for field in ("target", "content_source"):
            if details.get(field) == CONTENT_SOURCE:
                reasons.append(
                    "explicit_file_reference: details.{}={}".format(field, CONTENT_SOURCE)
                )
    return reasons


def _stat_key(stat) -> Tuple[int, ...]:
    return (stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)


@dataclass
class _Snapshot:
    path: Path
    stat_key: Tuple[int, ...]
    source: Dict[str, Any]
    raw_events: List[Dict[str, Any]]
    indices: Dict[int, int]
    ordered_events: List[Dict[str, Any]]
    times: List[float]


class MC2Store:
    """One router-owned, thread-safe cache; never writes source or project files."""

    def __init__(self, project):
        self.project = Path(project).resolve()
        self._snapshot = None  # type: Optional[_Snapshot]
        self._lock = threading.RLock()

    def _instructions(self) -> str:
        return (
            "Place the source at {} or configure {} with "
            '{{"path":"/absolute/path/to/MC2 data.json"}} '
            "(a project-relative path is also supported)."
        ).format(self.project / "MC2 data.json", self.project / "source.json")

    def _source_path(self) -> Path:
        config_path = self.project / "source.json"
        try:
            config_bytes = config_path.read_bytes()
        except FileNotFoundError:
            return (self.project / "MC2 data.json").resolve()
        except OSError as exc:
            raise MC2Error("Cannot read MC2 configuration {}: {}".format(config_path, exc)) from exc
        config = _parse_json(config_bytes, config_path)
        if not isinstance(config, dict) or not isinstance(config.get("path"), str):
            raise MC2Error(
                "MC2 configuration {} requires a string path. {}".format(
                    config_path, self._instructions()
                )
            )
        if not config["path"].strip() or "\x00" in config["path"]:
            raise MC2Error(
                "MC2 configuration {} has an invalid path. {}".format(
                    config_path, self._instructions()
                )
            )
        path = Path(config["path"])
        try:
            return (path if path.is_absolute() else self.project / path).resolve()
        except (OSError, RuntimeError) as exc:
            raise MC2Error("Invalid MC2 source path: {}".format(exc)) from exc

    def _read_error(self, path: Path, exc: OSError) -> MC2Error:
        if isinstance(exc, FileNotFoundError):
            return MC2Error("MC2 source not found: {}. {}".format(path, self._instructions()), 404)
        return MC2Error("Cannot read MC2 source {}: {}".format(path, exc))

    def _load(self) -> _Snapshot:
        with self._lock:
            path = self._source_path()
            try:
                key = _stat_key(path.stat())
            except OSError as exc:
                raise self._read_error(path, exc) from exc
            cached = self._snapshot
            if cached is not None and cached.path == path and cached.stat_key == key:
                return cached

            # Read and hash the very same bytes. Do not cache a read while the
            # file is changing or being atomically replaced underneath us.
            for _ in range(3):
                try:
                    with path.open("rb") as stream:
                        before = _stat_key(os.fstat(stream.fileno()))
                        data = stream.read()
                        after = _stat_key(os.fstat(stream.fileno()))
                    current = _stat_key(path.stat())
                except OSError as exc:
                    raise self._read_error(path, exc) from exc
                if before == after == current:
                    break
            else:
                raise MC2Error(
                    "MC2 source changed while reading {}; retry the request.".format(path), 409
                )

            document = _parse_json(data, path)
            if not isinstance(document, dict) or not isinstance(document.get("events"), list):
                raise MC2Error("MC2 source {} must be an object with an events array.".format(path))
            events = document["events"]
            indices = {}  # type: Dict[int, int]
            for index, event in enumerate(events):
                location = "MC2 source {} events[{}]".format(path, index)
                if not isinstance(event, dict):
                    raise MC2Error(location + " must be an event object.")
                event_id = event.get("id")
                if type(event_id) is not int:
                    raise MC2Error(location + " requires an integer id (not a boolean).")
                if event_id in indices:
                    raise MC2Error(
                        "{} duplicates id {} from events[{}]; IDs must be unique.".format(
                            location, event_id, indices[event_id]
                        )
                    )
                if not _finite_number(event.get("when")):
                    raise MC2Error(location + ".when must be a finite Unix timestamp number.")
                if not isinstance(event.get("short_name"), str):
                    raise MC2Error(location + ".short_name must be a string.")
                parties = event.get("parties")
                if not isinstance(parties, list) or not all(isinstance(p, str) for p in parties):
                    raise MC2Error(location + ".parties must be an array of strings.")
                # details is evidence, not normalized data: null, missing, and
                # other JSON values are preserved and only objects are matched.
                indices[event_id] = index
            if ANCHOR_ID not in indices:
                raise MC2Error(
                    "MC2 source {} is missing fixed anchor event {}.".format(path, ANCHOR_ID)
                )
            ordered = sorted(events, key=lambda event: (event["when"], event["id"]))
            snapshot = _Snapshot(
                path=path,
                stat_key=current,
                source={
                    "path": str(path),
                    "sha256": hashlib.sha256(data).hexdigest(),
                    "event_count": len(events),
                },
                raw_events=events,
                indices=indices,
                ordered_events=ordered,
                times=[event["when"] for event in ordered],
            )
            self._snapshot = snapshot
            return snapshot

    def config(self) -> Dict[str, Any]:
        snapshot = self._load()
        index = snapshot.indices[ANCHOR_ID]
        anchor = snapshot.raw_events[index]
        return {
            "source": dict(snapshot.source),
            "anchor": {"event": copy.deepcopy(anchor), "json_index": index},
            "defaults": {"start": anchor["when"] - 24 * 3600, "end": anchor["when"] + 3600},
        }

    @staticmethod
    def _check_source(snapshot: _Snapshot, source_sha256: Optional[str]) -> None:
        if source_sha256 is not None and source_sha256 != snapshot.source["sha256"]:
            raise MC2Error(
                "MC2 source changed; reload /api/mc2/config before requesting evidence.", 409
            )

    def events(
        self,
        start: float,
        end: float,
        mode: str = "related",
        source_sha256: Optional[str] = None,
    ) -> Dict[str, Any]:
        if not _finite_number(start) or not _finite_number(end):
            raise MC2Error("start and end must be finite Unix timestamp numbers.")
        if start > end:
            raise MC2Error("start must be less than or equal to end (inclusive window).")
        if mode not in ("related", "all"):
            raise MC2Error("mode must be 'related' or 'all'.")
        snapshot = self._load()
        self._check_source(snapshot, source_sha256)
        left = bisect_left(snapshot.times, start)
        right = bisect_right(snapshot.times, end)
        rows = []
        related_count = 0
        for event in snapshot.ordered_events[left:right]:
            reasons = match_reasons(event)
            if reasons:
                related_count += 1
            if mode == "all" or reasons:
                rows.append(
                    {
                        "id": event["id"],
                        "when": event["when"],
                        "short_name": event["short_name"],
                        "parties": list(event["parties"]),
                        "match_reasons": reasons,
                    }
                )
        return {
            "events": rows,
            "window_count": right - left,
            "related_count": related_count,
            "start": start,
            "end": end,
            "mode": mode,
            "source": dict(snapshot.source),
        }

    def event(self, event_id: int, source_sha256: Optional[str] = None) -> Dict[str, Any]:
        if type(event_id) is not int:
            raise MC2Error("event_id must be an integer.")
        snapshot = self._load()
        self._check_source(snapshot, source_sha256)
        if event_id not in snapshot.indices:
            raise MC2Error(
                "MC2 event {} was not found in the configured source.".format(event_id), 404
            )
        index = snapshot.indices[event_id]
        event = snapshot.raw_events[index]
        return {
            "event": copy.deepcopy(event),
            "json_index": index,
            "source": dict(snapshot.source),
            "match_reasons": match_reasons(event),
        }
