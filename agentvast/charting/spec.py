import re
from .data import ChartError, date_value, missing

MARKS = {"bar", "line", "point", "rect"}
AGGREGATES = {"count", "sum", "mean", "median", "min", "max", "distinct"}
CHANNELS = {"x", "y", "color", "size", "tooltip", "detail", "order"}
TOP_KEYS = {"$schema", "title", "description", "data", "mark", "encoding", "width", "height"}
ENCODING_KEYS = {
    "field",
    "type",
    "title",
    "aggregate",
    "timeUnit",
    "bin",
    "sort",
    "stack",
    "scale",
    "axis",
    "legend",
}


def escaped(name):
    return re.sub(r"([\\.\[\]])", r"\\\1", name)


def actual_field(name):
    if not isinstance(name, str):
        return ""
    return re.sub(r"\\([.\[\]\\])", r"\1", name)


def check_spec(spec, rows, profile, interactions):
    errors, warnings = [], []

    def error(path, message):
        errors.append({"path": path, "message": message})

    if not isinstance(spec, dict):
        return {
            "valid": False,
            "errors": [{"path": "", "message": "spec 须为 JSON 对象"}],
            "warnings": [],
        }
    if not isinstance(interactions, list) or not all(isinstance(v, str) for v in interactions):
        return {
            "valid": False,
            "errors": [{"path": "/interactions", "message": "交互须为字符串数组"}],
            "warnings": [],
        }
    for key in set(spec) - TOP_KEYS:
        error("/" + key, "首版不支持此配置；数据变换先执行并登记，样式通过主题/属性面板调整")
    if spec.get("data", {"name": "chart_data"}) != {"name": "chart_data"}:
        error("/data", "须使用命名数据 chart_data，实际数据由注册版本注入")
    for key, low, high in (("width", 160, 1400), ("height", 140, 900)):
        if key in spec and (type(spec[key]) is not int or not low <= spec[key] <= high):
            error("/" + key, f"尺寸须为 {low}～{high} 的整数")
    mark = spec.get("mark")
    if isinstance(mark, dict):
        if set(mark) - {"type", "tooltip", "point"}:
            error("/mark", "图形样式由统一主题管理")
        if "point" in mark and not isinstance(mark["point"], bool):
            error("/mark/point", "首版 point 仅接受布尔值")
        mark = mark.get("type")
    if not isinstance(mark, str) or mark not in MARKS:
        error("/mark", "首版支持 bar、line、point、rect")
    encoding = spec.get("encoding")
    if not isinstance(encoding, dict):
        error("/encoding", "须指定 x/y 等字段映射")
        encoding = {}
    if not {"x", "y"}.issubset(encoding):
        error("/encoding", "须同时指定 x、y")
    fields = {f["name"]: f for f in profile["fields"]}
    for channel, definitions in encoding.items():
        if channel not in CHANNELS:
            error("/encoding/" + channel, "首版不支持此通道")
        for definition in definitions if isinstance(definitions, list) else [definitions]:
            path = "/encoding/" + channel
            if not isinstance(definition, dict):
                error(path, "通道须为字段映射对象")
                continue
            if set(definition) - ENCODING_KEYS:
                error(path, "不支持的编码属性")
            name = definition.get("field")
            field = actual_field(name) if isinstance(name, str) else None
            aggregate = definition.get("aggregate")
            if aggregate is not None and (
                not isinstance(aggregate, str) or aggregate not in AGGREGATES
            ):
                error(path + "/aggregate", "不支持的聚合函数")
                continue
            if field not in fields and not (aggregate == "count" and name is None):
                error(path + "/field", "字段不存在：" + str(name))
                continue
            if field in fields and escaped(field) != name:
                error(path + "/field", "字段路径需转义为：" + escaped(field))
            kind = definition.get("type")
            if not isinstance(kind, str) or kind not in {
                "nominal",
                "ordinal",
                "quantitative",
                "temporal",
            }:
                error(path + "/type", "须声明 nominal/ordinal/quantitative/temporal")
                continue
            values = (
                [r[field] for r in rows if field in r and not missing(r[field])] if field else []
            )
            numeric = all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in values)
            if (
                kind == "quantitative"
                and not aggregate
                and aggregate not in {"count", "distinct"}
                or aggregate in {"sum", "mean", "median"}
            ) and not numeric:
                error(path, "数值编码或数值聚合引用了非数值字段")
            if kind == "temporal" and not all(date_value(v) for v in values):
                error(path, "时间字段须为 ISO 日期/时间，请先规范化")
            if (
                kind == "quantitative"
                and field in fields
                and fields[field]["semantic_type"] == "nominal"
            ):
                warnings.append("字段 " + field + " 可能是编号，请确认作为连续量的依据")
            sort = definition.get("sort")
            if (
                isinstance(sort, dict)
                and "field" in sort
                and actual_field(sort["field"]) not in fields
            ):
                error(path + "/sort/field", "排序字段不存在")
            scale = definition.get("scale")
            if isinstance(scale, dict):
                if set(scale) - {"type", "zero", "reverse", "nice"}:
                    error(path + "/scale", "比例尺范围和配色由数据与统一主题控制")
                if scale.get("type") == "log" and (not numeric or any(v <= 0 for v in values)):
                    error(path + "/scale", "对数比例尺包含非正值或非数值")
                if mark == "bar" and scale.get("zero") is False:
                    warnings.append("柱状图截断零基线，请核对表达是否误导")
            for guide in ("axis", "legend"):
                if guide in definition and definition[guide] is not None:
                    g = definition[guide]
                    if not isinstance(g, dict) or set(g) - {
                        "title",
                        "format",
                        "labelAngle",
                        "orient",
                        "grid",
                    }:
                        error(path + "/" + guide, "仅允许标题/格式/方向等声明属性，样式由主题管理")
    unknown = set(interactions) - {"tooltip", "select", "zoom", "legend"}
    if unknown:
        error("/interactions", "不支持的交互：" + ",".join(sorted(unknown)))
    if "select" in interactions and "legend" in interactions:
        error("/interactions", "首版点选与图例筛选分别启用，避免覆盖选择状态")
    definitions = [d for value in encoding.values() for d in (value if isinstance(value, list) else [value]) if isinstance(d, dict)]
    if "select" in interactions and any(d.get("aggregate") for d in definitions) and not any(
        isinstance(encoding.get(c), dict) and encoding[c].get("field") and not encoding[c].get("aggregate")
        for c in ("x", "y", "color", "size")
    ):
        error("/interactions", "聚合图表点选需要可区分的 x/y/color/size 分组字段")
    if "legend" in interactions and (
        not isinstance(encoding.get("color"), dict)
        or encoding["color"].get("type") not in ("nominal", "ordinal")
    ):
        error("/interactions", "图例筛选需要离散的 color 分组字段")
    if mark == "rect" and not isinstance(encoding.get("color"), dict):
        error("/encoding/color", "热力图需要颜色数值或类别映射")
    if "zoom" in interactions and not all(
        isinstance(encoding.get(c), dict)
        and encoding[c].get("type") in {"quantitative", "temporal"}
        for c in ("x", "y")
    ):
        error("/interactions", "范围缩放需要连续型 x/y 坐标轴")
    if any(f["missing_count"] for f in profile["fields"]):
        warnings.append("数据含缺失值，部分标记可能无法展示；原始数据未丢弃")
    color = encoding.get("color", {})
    if (
        isinstance(color, dict)
        and fields.get(actual_field(color.get("field", "")), {}).get("unique_count", 0) > 8
    ):
        warnings.append("颜色类别超过 8 种，请考虑筛选或分面")
    return {
        "valid": not errors,
        "errors": errors,
        "warnings": list(dict.fromkeys(warnings)),
        "visual_review": "not_performed",
    }


def template_spec(kind, x, y, color=None, title="", aggregate=None):
    mark = {"bar": "bar", "line": "line", "scatter": "point", "heatmap": "rect"}.get(kind, kind)
    if not isinstance(mark, str) or mark not in MARKS:
        raise ChartError("未知图表模板")
    spec = {
        "data": {"name": "chart_data"},
        "mark": mark,
        "title": title,
        "encoding": {
            "x": {"field": escaped(x["name"]), "type": x["semantic_type"], "title": x["name"]},
            "y": {"field": escaped(y["name"]), "type": y["semantic_type"], "title": y["name"]},
        },
    }
    if aggregate:
        spec["encoding"]["y"]["aggregate"] = aggregate
    if color:
        spec["encoding"]["color"] = {
            "field": escaped(color["name"]),
            "type": color["semantic_type"],
            "title": color["name"],
        }
    return spec
