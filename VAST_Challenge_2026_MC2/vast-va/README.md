# VAST VA

独立的 VAST 任务可视分析系统。**不接入、不修改、不依赖 AgentVAST 工作台。**

首版：一个发帖锚点 → UTC 时间窗口 → 事件时间线 → 事件表与原始 JSON 联动。

## MC2 原版部门分层图优化（当前入口）

入口：`result/posting-department-layers-polished/index.html`。这是用户确认的原版 `posting-department-layers-v5` 的布局优化，保留上方横向控件、中央主图、下方证据；不是侧栏替代应用。直接用浏览器打开，不需要启动 18765 后端。

- 将重复图例与标题移出 SVG，扩大主图相对面积，增大人员标签、减弱网格。
- 「部门与显示设置」中的「强调链路」只降低其他链路亮度，不删除点线；与部门聚焦组合使用。
- 多个行为点在屏幕上相邻或重叠时，点击可列出候选，逐条查看原始 JSON；不移动时间、不合并行为。
- 保留分层 / 平面、层间距、三主题筛选、发布前后 5 秒、自定义窗口、黑白线型、主题、键盘和证据表。
- 筛选后保留的旧证据明确标为范围外；手机仅图表内部横向滚动。
- 252 条行为、19 人、6 部门、249 条衔接（147 跨部门）及原始记录不变。邻接不等于因果，时间差不等于测得的传输耗时。

```bash
node scripts/build_department_polish.mjs
.venv/bin/python -I scratch/check_department_polish.py
.venv/bin/python -I scripts/record_department_polish.py
open result/posting-department-layers-polished/index.html
```

检查与截图：产物目录的 `browser-checks.json`、`page-preview.png`、`page-dark.png`、`page-mobile.png`、`emphasis-hiddenorca.png` 和 `overlap-candidates.png`。本版是引用原 Run `vis_bcb9a592c7db` revision 3 的本地 UI 候选；没有改变 3/3 正式版本预算，也不是正式 revision 4。原 v4/v5 产物保持不变。来源、设计和局限见 `ui-verification.json`。

## MC2 侧栏替代样机（非当前目标）

此前替代样机：`result/chain-explorer-ui/index.html`，直接用浏览器打开，无需后端服务。

- 以传递图为主体，侧栏集中三文件主题、时间窗口与部门筛选；手机默认折叠筛选。
- 保留部门分层 / 平面切换、层间距、跨部门连线、发布前后 5 秒、键盘选择和行为表。
- 点选行为打开证据浮层，可关闭或按 Escape；原始 JSON、组织来源和衔接依据保留。
- 支持专注图表、浅色 / 深色 / 跟随系统与黑白线型模式。窄屏图表在自身容器内横向滚动，未把十天数据压缩成不可读缩略图。
- 固定数据仍是 252 条行为、19 人、6 部门、249 条衔接线（其中 147 条跨部门）。连线含义没有改变，不代表完整因果链。

在本目录重建和验证：

```bash
node scripts/build_chain_explorer.mjs
python3 -I scratch/check_chain_explorer.py
```

前端构建依赖由独立 `frontend/package.json` 声明；新入口不从上级工作台解析依赖。旧 v4/v5 产物保持不变。本版是 UI 候选产物，引用原 Run `vis_bcb9a592c7db` 的第 3 版；该 Run 的 3/3 正式版本预算未被修改，本版不冒充第 4 个正式 revision。校验结果见产物目录的 `browser-checks.json`。

## MC2 首页界面迭代

默认首页采用三栏调查工作台：左侧固定发布锚点，中间筛选、时间分布与行为表，右侧核验完整原始 JSON。来源路径、校验值与关联规则按需展开；支持浅色、深色及跟随系统。窄屏依次排列各区域，表格只在自身容器内横向滚动。

此轮仅调整默认 MC2 首页，不改变 UTC、精确关联、分页或证据语义，也不修改 VisualLab、MC1 复现页面及上级系统。

## 1063 LeakAnalysis 复现

独立入口：`http://127.0.0.1:18887/?view=leak-replica`。
根据 1063 文档重建三栏联动、频道时间流、证据阶梯、Judge 条带、消息网络、行为热力图及指纹。
使用真实 MC1 全量 912 条消息；不是原作者源码或模型的等价实现。
启动、功能对照和未还原部分见 [复现说明](docs/LeakReplica.md)，详细规则见
[数据契约](docs/LeakReplicaDataContract.md)。原 MC2 首页与 VisualLab 保留。

## 视觉设计实验 v2

独立样机地址：`http://127.0.0.1:18765/?view=visual-lab`。默认首页保留首版。

先由当前本地源生成只读派生数据，再构建前端：

```bash
.venv/bin/python scripts/build_visual_lab.py
cd frontend
npm run build
```

实验包含活动背景、文件主题切换、任务交互泳道、发帖相对时间比较、按需原始证据与本次调查收藏。
只取三个文件主题的精确结构化引用，不能据此得出完整因果链；三组主题不是正常对照组。
生成的 `frontend/public/visual-lab.json` 为本地派生产物，已忽略提交，源数据没有被修改。

设计修订见 [可视分析设计协议 v2](docs/VisualDesignProtocolV2.md)，可复用生成要求见
[设计优先提示词](prompts/visual_design_v2.md)。本版先验证设计，尚未将协议接入自动 RAG 流程。

## 目录

- `vast_va/`：独立只读后端，入口 `python -m vast_va`。
- `frontend/`：独立 React 应用，无 AgentVAST 导航、终端或观察器。
- `tests/`：本系统自己的 Python 与时间线测试。
- `source.json`：本地数据路径配置（忽略提交）；原始数据只读。
- `scratch/`、`result/`：临时验证与产物（忽略提交）。

## 安装与运行

在本目录执行：

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
cp source.example.json source.json
# 编辑 source.json，填入实际 MC2 data.json 路径
cd frontend
npm install
npm run build
cd ..
.venv/bin/python -m vast_va --port 18765
```

打开 `http://127.0.0.1:18765/`。前端由本系统后端直接提供，不需要 AgentVAST 服务。

开发热更新：先在本目录启动上面的后端，再在 `frontend/` 执行 `npm run dev`，打开 `http://127.0.0.1:13000/`。

当前机器没有 npm。初次验证使用本项目独立 `node_modules`（从本机缓存复制，不使用指向原应用的符号链接），可以直接执行：

```bash
cd frontend
./node_modules/.bin/tsc && ./node_modules/.bin/vite build
```

若本机加载 Rollup 原生模块时出现 `ERR_DLOPEN_FAILED` / Team IDs 签名不匹配，可在 `frontend/` 使用现有 esbuild 的备用构建（无热更新，不需要更改系统签名设置）：

```bash
node node_modules/typescript/bin/tsc && node build-local.mjs
```

然后直接打开后端的 `http://127.0.0.1:18765/`。备用构建从同一 React 入口生成生产包，保留 `public/` 资源，不删除原有构建文件。

Python 环境是本项目新建的 `.venv`；未改动原系统依赖。

## 验证

```bash
.venv/bin/python -m pytest -c pytest.ini tests -q
node --test tests/test_mc2_runtime.mjs
```

可选真实浏览器验证需要 Google Chrome 和 Playwright；当前驱动位于 `scratch/browser_check.py`，连接本系统开发端口 13000/18765。旧集成版截图仅保存在 `result/legacy-integrated-verification/` 作为历史，不是本系统验收结论。

详细数据口径见 [证据浏览说明](docs/MC2EvidenceBrowser.md)。这只是任务专用 VA 系统的起点，不代表已经完成 VAST 题目分析，也不自动输出因果链或答案。
