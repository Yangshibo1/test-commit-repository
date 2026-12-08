"""Validate the analytical inputs to a visualization, before choosing a chart."""

from .workflow import require, text

ACTIONS = {
    "identify", "compare", "summarize", "lookup", "locate", "browse", "explore",
    "trace", "derive", "annotate", "record",
}
STRUCTURES = {"table", "network", "tree", "field", "geometry", "set", "sequence"}
REQUIREMENTS = {"entity", "attribute", "relationship", "derived", "baseline", "position", "grid"}
ATTRIBUTE_TYPES = {"nominal", "ordinal", "quantitative"}
RELATION_TYPES = {"grouping", "ordering", "pairing", "hierarchy", "explicit_link", "inferred_link"}
TARGETS = {"value", "extreme", "trend", "distribution", "outlier", "pattern", "association",
           "similarity", "topology", "path", "spatial_shape"}
PATH_RELATIONS = {"hierarchy", "explicit_link", "inferred_link"}


def _object(value, label):
    require(isinstance(value, dict), f"{label} must be an object")
    return value


def _labels(value, label, allowed=None, *, empty=False):
    require(isinstance(value, list) and (empty or value) and all(text(item) for item in value),
            f"{label} must be a list of identifiers")
    require(len(set(value)) == len(value), f"{label} contains duplicate identifiers")
    if allowed is not None:
        unknown = set(value) - set(allowed)
        require(not unknown, f"{label} contains unknown entries: {', '.join(sorted(unknown))}")
    return value


def _entries(value, label, key="id"):
    require(isinstance(value, list) and value, f"{label} must be a nonempty list")
    entries = {}
    for entry in value:
        _object(entry, label)
        identifier = entry.get(key)
        require(text(identifier), f"{label} entry requires {key}")
        require(identifier not in entries, f"{label} contains duplicate {key}: {identifier}")
        entries[identifier] = entry
    return entries


def _explain(value, label, *keys):
    for key in keys:
        require(text(value.get(key)), f"{label}.{key} must explain the actual task or data")


def validate_abstraction(value, profile, rows):
    _object(value, "abstraction")
    task = _object(value.get("task"), "task")
    data = _object(value.get("data"), "data")
    _explain(task, "task", "goal")
    require(task.get("purpose") in ("present", "discover", "produce"),
            "task.purpose must be present, discover or produce")
    _explain(data, "data", "grain")
    _labels(data.get("structures"), "data.structures", STRUCTURES)
    _labels(data.get("constraints"), "data.constraints", empty=True)

    actual = {entry["name"]: entry for entry in profile["fields"]}
    actual["__row_id"] = {"type": "string", "missing_count": 0}
    attributes = _entries(data.get("attributes"), "data.attributes", "field")
    for field, attribute in attributes.items():
        label = f"attribute {field}"
        require(field in actual, f"{label} is absent from the data snapshot")
        _explain(attribute, label, "meaning")
        kind = attribute.get("type")
        role = attribute.get("role")
        require(kind in ATTRIBUTE_TYPES, f"{label}.type must be nominal, ordinal or quantitative")
        require(role in ("identifier", "group", "measure", "order", "source", "target", "context"),
                f"{label} needs an analytical role")
        if role in ("identifier", "source", "target"):
            require(kind == "nominal", f"{label} is an identifier and must be nominal")
        semantic = attribute.get("semantic")
        require(semantic in (None, "temporal", "spatial"), f"{label}.semantic must be temporal or spatial")
        if kind == "quantitative":
            require(all(type(row.get(field)) in (int, float) for row in rows if row.get(field) is not None),
                    f"{label} must contain numeric values for quantitative encoding")
        if kind == "quantitative" or semantic:
            _explain(attribute, label, "unit")
        if semantic:
            _explain(attribute, label, "reference")
    keys = _labels(data.get("key_fields"), "data.key_fields", attributes)
    values = [tuple(row.get(key) for key in keys) for row in rows]
    require(all(None not in item and "" not in item for item in values), "data.key_fields contain missing values")
    require(len(set(values)) == len(values), "data.key_fields do not uniquely identify records at the stated grain")

    requirements = _entries(data.get("requirements"), "data.requirements")
    unavailable = {}
    for identifier, entry in requirements.items():
        label = f"requirement {identifier}"
        _explain(entry, label, "meaning", "basis")
        require(entry.get("kind") in REQUIREMENTS, f"{label} needs a supported data element kind")
        status = entry.get("status")
        require(status in ("available", "derived", "missing"), f"{label} has an invalid evidence status")
        fields = _labels(entry.get("fields"), f"{label}.fields", attributes, empty=status == "missing")
        if status == "derived":
            _explain(entry, label, "derivation")
        if entry["kind"] == "relationship":
            relation = entry.get("relation_type")
            require(relation in RELATION_TYPES, f"{label} must distinguish the type of relationship")
            if status != "missing" and relation in ("explicit_link", "inferred_link"):
                require(len(fields) >= 2, f"{label} needs source and target fields")
                roles = {attributes[field]["role"] for field in fields}
                require({"source", "target"} <= roles, f"{label} must declare source and target roles")
                require(relation != "inferred_link" or status == "derived",
                        f"{label} must state how the inferred link was derived")
        if status == "missing":
            unavailable[identifier] = entry["basis"]
        else:
            empty_fields = [field for field in fields if actual[field]["missing_count"] == len(rows)]
            if empty_fields:
                unavailable[identifier] = f"All values are missing for {', '.join(empty_fields)}"

    operations = _entries(task.get("operations"), "task.operations")
    primary = task.get("primary_task")
    require(text(primary) and primary in operations, "task.primary_task must name an operation")
    blocked = {}
    operation_inputs = {}
    for identifier, operation in operations.items():
        label = f"operation {identifier}"
        _explain(operation, label, "target", "description", "output", "success_criterion")
        require(operation.get("action") in ACTIONS, f"{label} needs a supported analytical action")
        require(operation.get("target_kind") in TARGETS, f"{label} needs a supported target kind")
        if operation["action"] == "compare":
            _explain(operation, label, "comparison_basis")
        inputs = _labels(operation.get("inputs"), f"{label}.inputs", requirements)
        dependencies = _labels(operation.get("depends_on"), f"{label}.depends_on", operation_inputs, empty=True)
        effective_inputs = set(inputs)
        for dependency in dependencies:
            effective_inputs.update(operation_inputs[dependency])
        if operation["target_kind"] in ("path", "topology"):
            require(any(requirements[key]["kind"] == "relationship"
                        and requirements[key]["relation_type"] in PATH_RELATIONS for key in effective_inputs),
                    f"{label} needs a link or hierarchy requirement; ordering alone does not describe a path")
        missing = [f"{key}: {unavailable[key]}" for key in inputs if key in unavailable]
        missing.extend(f"depends on blocked operation {key}" for key in dependencies if key in blocked)
        if missing:
            blocked[identifier] = missing
        operation_inputs[identifier] = effective_inputs
    return {
        "primary_task": primary,
        "ready": primary not in blocked,
        "ready_tasks": [identifier for identifier in operations if identifier not in blocked],
        "blocked_tasks": blocked,
        "primary_input_fields": sorted({
            field for identifier in operation_inputs[primary] for field in requirements[identifier]["fields"]
        }),
    }


def validate_design_support(design, abstraction):
    readiness = abstraction["readiness"]
    attributes = {entry["field"] for entry in abstraction["data"]["attributes"]}
    encoded_fields = set()
    for channel, encoding in design["encodings"].items():
        if "field" in encoding:
            require(encoding["field"] in attributes,
                    f"Encoding {channel} uses a field not declared in the data abstraction: {encoding['field']}")
            encoded_fields.add(encoding["field"])
    require(encoded_fields.intersection(readiness["primary_input_fields"]),
            "The design must encode a data field used by the primary task")
    for candidate in design["candidates"]:
        tasks = _labels(candidate.get("supports_tasks"), f"candidate {candidate['id']}.supports_tasks",
                        readiness["ready_tasks"])
        if candidate["id"] == design["selected_candidate"]:
            require(readiness["primary_task"] in tasks, "The selected candidate must support the primary task")
