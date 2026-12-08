import csv
import hashlib
import io
import json
import math
import re
from collections import Counter
from datetime import datetime

MAX_BYTES = 8 * 1024 * 1024
MAX_ROWS = 20000
MAX_COLUMNS = 64


class ChartError(ValueError):
    def __init__(self, message, status=400, details=None):
        super().__init__(message)
        self.status = status
        self.details = details or {}


def dump(value):
    return json.dumps(
        value, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")
    )


def digest(value):
    return hashlib.sha256(dump(value).encode()).hexdigest()


def missing(value):
    return value is None or value == ""


def date_value(value):
    if not isinstance(value, str) or not re.match(r"^\d{4}-\d\d-\d\d(?:$|T| )", value):
        return False
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
        return True
    except ValueError:
        return False


def parse_dataset(filename, content):
    if not isinstance(content, str) or len(content.encode()) > MAX_BYTES:
        raise ChartError("文件须为 UTF-8 文本，大小不超过 8 MB")
    if filename.lower().endswith(".csv"):
        reader = csv.DictReader(io.StringIO(content.lstrip("\ufeff")))
        if not reader.fieldnames or len(reader.fieldnames) != len(set(reader.fieldnames)):
            raise ChartError("CSV 表头为空或有重复字段")
        rows = list(reader)
        if any(None in row or any(v is None for v in row.values()) for row in rows):
            raise ChartError("CSV 行与表头列数不一致")
        for field in reader.fieldnames:
            values = [r[field] for r in rows if not missing(r[field])]
            numeric = bool(values) and all(
                re.fullmatch(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?", v.strip())
                for v in values
            )
            # Leading-zero codes stay nominal, preserving IDs such as 0012.
            numeric = numeric and not any(re.match(r"^[-+]?0\d", v.strip()) for v in values)
            for row in rows:
                value = row[field]
                row[field] = None if missing(value) else float(value) if numeric else value
    elif filename.lower().endswith(".json"):
        try:
            rows = json.loads(content)
        except ValueError as e:
            raise ChartError("JSON 无法解析：" + str(e))
    else:
        raise ChartError("首版支持 CSV 或 JSON 记录数组")
    if not isinstance(rows, list) or not rows or not all(isinstance(r, dict) for r in rows):
        raise ChartError("数据须为非空记录数组")
    if len(rows) > MAX_ROWS:
        raise ChartError("首版每个数据视图最多 20,000 行，请先聚合；不会自动丢弃或抽样绘图数据")
    fields = list(dict.fromkeys(k for row in rows for k in row))
    if (
        not fields
        or len(fields) > MAX_COLUMNS
        or any(not isinstance(k, str) or not k.strip() for k in fields)
    ):
        raise ChartError("字段名称须非空，最多 64 列")
    if "__row_id" in fields:
        raise ChartError("__row_id 为保留字段，请先重命名")
    for index, row in enumerate(rows):
        for field in fields:
            value = row.setdefault(field, None)
            if (
                isinstance(value, (list, dict))
                or isinstance(value, float)
                and not math.isfinite(value)
            ):
                raise ChartError("仅支持有限数值、布尔、字符串和空值：" + field)
        row["__row_id"] = "row_" + str(index + 1)
    profile = []
    for field in fields:
        values = [r[field] for r in rows if not missing(r[field])]
        numeric = bool(values) and all(
            isinstance(v, (int, float)) and not isinstance(v, bool) for v in values
        )
        temporal = bool(values) and all(date_value(v) for v in values)
        counts = Counter(dump(v) for v in values)
        id_hint = bool(re.search(r"(?:^id$|_id$|编号|编码)", field, re.I))
        semantic = (
            "temporal" if temporal else "quantitative" if numeric and not id_hint else "nominal"
        )
        item = {
            "name": field,
            "type": (
                "number"
                if numeric
                else "string" if values and all(isinstance(v, str) for v in values) else "mixed"
            ),
            "semantic_type": semantic,
            "missing_count": len(rows) - len(values),
            "unique_count": len(counts),
            "top_values": [{"value": json.loads(v), "count": n} for v, n in counts.most_common(8)],
        }
        if numeric:
            item.update(
                min=min(values), max=max(values), mean=math.fsum(v / len(values) for v in values)
            )
        profile.append(item)
    return rows, {
        "row_count": len(rows),
        "field_count": len(fields),
        "fields": profile,
        "sample": rows[:5],
        "statistics_scope": "full_dataset",
        "row_ids_scope": "this_dataset_version",
    }
