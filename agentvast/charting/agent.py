import json
import shlex
import sys
from .data import ChartError


def agent_prompt(store, dataset_id, chart_id, content):
    content = content.replace("\r\n", "\n").strip()
    if not content or len(content) > 6000 or any(ord(c) < 32 and c not in "\n\t" for c in content):
        raise ChartError("请填写 1～6000 字修改/绘图要求，不含终端控制字符")
    data = store.dataset(dataset_id)
    chart = store.get(chart_id, effective=False) if chart_id else None
    if chart and chart["dataset_id"] != dataset_id:
        raise ChartError("图表与所选数据集不匹配")
    command = (
        shlex.quote(sys.executable)
        + " -m agentvast.chart_cli --project "
        + shlex.quote(str(store.project))
    )
    context = {
        "project_root": str(store.project),
        "dataset_id": dataset_id,
        "data_version": data["version"],
        "row_count": data["profile"]["row_count"],
        "fields": [
            {k: f[k] for k in ("name", "type", "semantic_type", "missing_count", "unique_count")}
            for f in data["profile"]["fields"]
        ],
    }
    if chart:
        context["current_chart"] = chart
    return (
        "用户要求使用 AgentVAST 的 Vega-Lite 图表模块完成以下任务。请沿用当前会话的工作约束。\n"
        "先通过 dataset.inspect 检查数据画像和来源；如需清洗/聚合，实际执行代码并用 dataset.register 登记结果。"
        '创建图表时生成 Vega-Lite 原生 JSON，data 固定为 {"name":"chart_data"}，只使用真实字段；首版支持 bar/line/point/rect。'
        "spec 不含 datasets、data.url、transform、params 或 config；模块注入注册数据、统一主题和声明交互。"
        "交互可选 tooltip、select、zoom、legend；select 与 legend 首版分别启用，zoom 需要连续 x/y 坐标。\n"
        "创建时在 UTF-8 JSON 文件中保存 {dataset_id,goal,design:{task,rationale},spec,interactions}，"
        "再调用 chart.create --payload-file 文件路径。修改时先 chart.get --chart ID，"
        "保存 {base_revision,request_id,changes:{spec,goal,interactions},note}，再 chart.patch --chart ID --payload-file 文件路径。"
        "保留已有人工设置，遇版本冲突重新读取。所有长 JSON 用文件传入，避免拼接 shell。\n"
        "校验失败需按返回路径修正；创建/修改均返回真实 PNG 路径，具备读图能力时必须实际打开预览检查，"
        "初稿后最多自动修订两次。没有读取图像时明确说明未视觉审查，不声称检查通过。"
        "完成后给出图表 ID、版本、预览路径，以及表达依据和仍存在的问题。\n\n"
        "命令入口：\n"
        + command
        + " dataset.inspect --dataset "
        + shlex.quote(dataset_id)
        + "\n"
        + command
        + " chart.create --payload-file <JSON文件>\n"
        + command
        + " chart.get --chart <图表ID>\n"
        + command
        + " chart.patch --chart <图表ID> --payload-file <JSON文件>\n\n"
        "关联上下文（引用资料）：\n"
        + json.dumps(context, ensure_ascii=False, indent=2)
        + "\n\n用户要求：\n"
        + content
    )
