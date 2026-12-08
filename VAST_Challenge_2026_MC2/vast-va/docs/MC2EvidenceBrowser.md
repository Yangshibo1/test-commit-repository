# MC2 单锚点证据浏览

本功能属于 `vast-va/` 独立 VA 系统，不属于 AgentVAST。启动见 [项目说明](../README.md)。

## 数据配置

本项目根目录的 `source.json`：

```json
{"path":"/absolute/path/to/MC2 data.json"}
```

相对路径以本项目为基准；未配置时从本项目根目录的 `MC2 data.json` 读取。不会读取 AgentVAST 的 `.agentvast` 配置、复制或改写原始数据，也没有允许 HTTP 请求指定任意文件的接口。

## 操作和数据口径

- 固定锚点 `373902`；默认前 24 小时至后 1 小时，不保证覆盖完整来源过程。
- 以 `when` 的 Unix 秒值为事实；输入、轴和显示均为 UTC，不自动换算无时区的挑战文字。
- 起止闭区间；修改输入后点击「应用」才更新。允许不含锚点的窗口，并明确提示锚点在窗口之外。
- 「直接相关」＝锚点自身、`parties` 精确含 `person:john_windward` 或 `Agent/person:john_windward`，或对象型 `details.target/content_source` 精确等于 `SwiftWren.txt`。本人和 Agent 标识不合并；仅共享 `system:saidit` 不命中；不做模糊、文件名归一化或嵌套猜测。
- 可切换窗口内全部事件。按唯一事件 ID 计数，不将 `post_saidit` 和 `saidit_post` 合并为帖子数。
- 时间线横轴为已应用窗口；纵向错开只为避让，不表示数量、类别或因果。重叠点击列出候选，明确选择；密集窗口不抽样或丢点。
- 时间线和表格双向同步选择，表格每页 100 条，时间线始终包含整个结果集。表格按钮是键盘操作入口。
- 原始证据保留完整事件 JSON、源路径、SHA-256、`events` 零基下标。UTC 和相对时间单独标注为派生值；`null`、缺省及未知字段不补写，文件名引用不伪装为正文。
- 缓存随文件状态失效，列表和详情验证源哈希；变化返回 409，要求重新加载，不混用快照。取消请求和版本检查防止旧请求覆盖新选择。

## 只读 API

- `GET /api/mc2/config`
- `GET /api/mc2/events?start=...&end=...&mode=related|all&source_sha256=...`
- `GET /api/mc2/events/{id}?source_sha256=...`

不提供网络图、多锚点比较、自动溯源、风险评分或因果判断。真实数据共 185,147 条原始事件，默认窗口 1,148 条、直接相关 27 条。

浏览器检查验证交互和证据一致性，不是用户研究、设计效益验证或 VAST 解题结论。新系统结果放在本项目 `result/standalone-verification/`；旧集成版记录仅为撤回前的历史。
