"""Versioned conversation checkpoints. User replies are recorded, not authenticated.

This guards tool transitions; it does not intercept arbitrary shell/rendering code.
"""
import hashlib
from .workflow import read, write, require, text, sha

ORDER = ("problem", "abstraction", "encoding", "prototype")
FIELDS = {
    "problem": ("question", "scope", "finding", "limitations"),
    "abstraction": ("tasks", "data_objects", "fields", "transformations", "limitations"),
    "encoding": ("candidates", "encodings", "rationale", "interactions"),
    "prototype": ("summary", "evaluation", "changes"),
}


def load(folder):
    path = folder / "interaction.json"
    return read(path) if path.exists() else {"schema": "visual-interaction/1", "state_version": 0, "checkpoints": {}}


def document(folder, entry):
    path = folder / entry["document"]
    require(sha(path) == entry["digest"], "Checkpoint presentation changed; present a new version")
    return read(path)


def summary(state):
    pending = next((k for k in ORDER if state["checkpoints"].get(k, {}).get("status") != "accepted"), None)
    entry = state["checkpoints"].get(pending, {})
    return dict(state, next_checkpoint=pending,
                next_action="continue" if pending is None else
                "wait_for_user" if entry.get("status") == "presented" else "prepare_presentation")


def status(store, run):
    folder, manifest = store.state(run)
    require(manifest.get("interactive"), "This run was not initialized with --interactive")
    state = load(folder)
    for entry in state["checkpoints"].values():
        document(folder, entry)
    encoding = state["checkpoints"].get("encoding")
    if encoding and encoding["status"] == "accepted":
        value = document(folder, encoding)
        if value["binding"]["design"] != spec_digest(read(folder / "design.json")["spec"]):
            encoding["status"] = "stale"
            invalidate(state, "encoding")
    prototype = state["checkpoints"].get("prototype")
    if prototype and prototype["status"] == "accepted" and manifest["head"]:
        _, _, record = store.version(run)
        if document(folder, prototype)["binding"]["artifact"] != record["artifact_digest"]:
            prototype["status"] = "stale"
    return summary(state)


def event(folder, state, value):
    sequence = state["state_version"] + 1
    path = folder / "interactions" / ("{:04d}.json".format(sequence))
    require(not path.exists(), "Interaction journal already contains this state version")
    write(path, value)
    state["state_version"] = sequence
    write(folder / "interaction.json", state)


def invalidate(state, checkpoint):
    for k in ORDER[ORDER.index(checkpoint) + 1:]:
        if k in state["checkpoints"]:
            state["checkpoints"][k]["status"] = "stale"


def present(store, run, checkpoint, payload, base):
    require(checkpoint in ORDER, "Unknown checkpoint")
    require(isinstance(payload, dict), "Presentation must be an object")
    for key in FIELDS[checkpoint]:
        require(key in payload and payload[key] is not None, "Presentation requires " + key)
    if checkpoint == "abstraction":
        require(isinstance(payload["tasks"], list) and payload["tasks"], "Show abstract analysis tasks")
        require(isinstance(payload["fields"], list) and payload["fields"], "Show data fields and their types/roles")
    with store.locked(run) as folder:
        _, manifest = store.state(run)
        require(manifest.get("interactive"), "Initialize with --interactive")
        state = load(folder)
        require(base == state["state_version"], "Stale interaction state; inspect checkpoint.status")
        if checkpoint == "abstraction":
            fields = {f["name"] for f in read(folder / "profile.json")["fields"]}
            require(all(isinstance(f, dict) and f.get("name") in fields and text(f.get("type")) and text(f.get("role")) for f in payload["fields"]),
                    "Abstraction fields must name existing data fields and show their type and role")
        parents = {}
        for key in ORDER[:ORDER.index(checkpoint)]:
            entry = state["checkpoints"].get(key)
            require(entry is not None and entry["status"] in {"presented", "accepted"}, "Present upstream checkpoint first: " + key)
            document(folder, entry)
            parents[key] = entry["digest"]
        binding = {"data": manifest["snapshots"]["data.json"], "parents": parents}
        if checkpoint == "encoding":
            pending = read(folder / "design.json")
            require(payload["encodings"] == pending["spec"]["encodings"], "Presentation must show the actual design encodings")
            require(payload["candidates"] == pending["spec"]["candidates"], "Presentation must show the actual candidate designs")
            binding["design"] = spec_digest(pending["spec"])
        if checkpoint == "prototype":
            _, _, record = store.version(run)
            binding["artifact"] = record["artifact_digest"]
            binding["revision"] = record["revision"]
        path = "presentations/{}_{}.json".format(checkpoint, state["state_version"] + 1)
        write(folder / path, {"checkpoint": checkpoint, "presentation_version": state["state_version"] + 1,
                              "content": payload, "binding": binding})
        entry = {"document": path, "digest": sha(folder / path), "status": "presented"}
        state["checkpoints"][checkpoint] = entry
        invalidate(state, checkpoint)
        event(folder, state, {"action": "present", "checkpoint": checkpoint, "entry": dict(entry)})
        manifest["status"] = "waiting_for_user"
        manifest.pop("final_revision", None)
        write(folder / "manifest.json", manifest)
        return dict(summary(state), presentation=read(folder / path), presentation_digest=entry["digest"],
                    review_url="http://127.0.0.1:3000/?page=studio&run=" + run)


def spec_digest(spec):
    return hashlib.sha256(__import__("json").dumps(spec, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def approved(folder, manifest, needed, record=None):
    if not manifest.get("interactive"):
        return
    state = load(folder)
    for path in (folder / "review-panel/feedback").glob("*.json"):
        feedback = read(path)
        request = feedback["request"]
        if (feedback["status"] in {"pending", "received"} and request["kind"] == "revise"
                and request["checkpoint"] in needed
                and state["checkpoints"].get(request["checkpoint"], {}).get("digest") == request["presentation_digest"]):
            raise ValueError("Review panel has an unresolved revision request: " + request["checkpoint"])
    for key in needed:
        entry = state["checkpoints"].get(key)
        require(entry and entry["status"] == "accepted", "Waiting for user confirmation: " + key)
        value = document(folder, entry)
        binding = value["binding"]
        require(binding["data"] == manifest["snapshots"]["data.json"], "Checkpoint data version is stale")
        for parent, digest in binding["parents"].items():
            require(state["checkpoints"][parent]["status"] == "accepted" and state["checkpoints"][parent]["digest"] == digest,
                    "Upstream confirmation changed: " + parent)
        if key == "encoding":
            require(binding["design"] == spec_digest(read(folder / "design.json")["spec"]), "Encoding changed; show the new design and obtain confirmation")
        if key == "prototype" and record is not None:
            require(binding["artifact"] == record["artifact_digest"], "Prototype confirmation belongs to another rendered version")


def respond(store, run, checkpoint, reply, base, digest):
    require(checkpoint in ORDER and isinstance(reply, dict), "Specify checkpoint and reply object")
    require(reply.get("decision") in {"accept", "revise"} and text(reply.get("user_message")), "Record the actual user reply and decision")
    with store.locked(run):
        return respond_unlocked(store, run, checkpoint, reply, base, digest)


def respond_unlocked(store, run, checkpoint, reply, base, digest):
    """Internal: caller must hold the workflow lock."""
    folder = store.folder(run)
    _, manifest = store.state(run)
    require(manifest.get("interactive"), "Initialize with --interactive")
    state = load(folder)
    require(base == state["state_version"], "Stale interaction state")
    entry = state["checkpoints"].get(checkpoint)
    require(entry and entry["status"] == "presented" and digest == entry["digest"], "Reply must target the current displayed presentation")
    value = document(folder, entry)
    if reply["decision"] == "accept":
        approved(folder, manifest, ORDER[:ORDER.index(checkpoint)])
        for parent, expected in value["binding"]["parents"].items():
            require(state["checkpoints"][parent]["digest"] == expected, "Upstream presentation changed")
        if checkpoint == "encoding":
            require(value["binding"]["design"] == spec_digest(read(folder / "design.json")["spec"]), "Displayed encoding is stale")
        if checkpoint == "prototype":
            _, _, current = store.version(run)
            require(value["binding"]["artifact"] == current["artifact_digest"], "Displayed prototype is stale")
    entry["status"] = "accepted" if reply["decision"] == "accept" else "changes_requested"
    if reply["decision"] != "accept":
        invalidate(state, checkpoint)
    event(folder, state, {"action": "reply", "checkpoint": checkpoint, "presentation_digest": digest, "reply": reply,
                         "provenance": "Agent-recorded user message; not independently authenticated"})
    manifest["status"] = "interactive_ready" if reply["decision"] == "accept" else "changes_requested"
    manifest.pop("final_revision", None)
    write(folder / "manifest.json", manifest)
    return summary(state)
