# 1063 LeakAnalysis 文档引导复现

## 定位

这是根据 `1063-doc.pdf`（*LeakAnalysis: Investigation of the Embargo Breach*，两页、图 1–3）独立实现的本地可视分析系统，不是原作者软件，不是获得原始源码后的逐像素或算法等价复刻。使用原始 **MC1** 数据，不将 MC1 的结论套到 MC2。所有代码位于独立 `vast-va/`，没有接入上级 AgentVAST。

## 启动

```sh
# 在 vast-va/ 内；MC1_SOURCE 由使用者指定本机原始 MC1_final_00.json 路径
.venv/bin/python -I scripts/build_leak_replica.py --source "$MC1_SOURCE"
cd frontend
./node_modules/.bin/tsc && ./node_modules/.bin/vite build
cd ..
.venv/bin/python -m vast_va --port 18887
```

打开 `http://127.0.0.1:18887/?view=leak-replica`。原有 MC2 首页和 `?view=visual-lab` 保留。端口可另行指定。当前机器已有其他服务占用 18765/18766，因此这次运行使用 18887；没有终止已有进程。

生成的 `frontend/public/leak-replica.json` 包含原始证据，已忽略提交。原始数据只读；不需要外部模型、远程脚本、CDN 或网络上传。

## 对照表

| 原文视图 / 功能 | 本地实现 | 忠实程度及限制 |
| --- | --- | --- |
| 图 1 的三栏：筛选、中央对齐视图、右侧上下文 | `LeakReplica.tsx` / scoped CSS | 按图重建紧凑浅色仪表布局；尺寸、控件细节和小屏安排为重建选择，不是像素级等价 |
| Official/Personal/Anonymous FleX、Comms/Side Huddle、Direct Messages | `Timeline.tsx` 频道流 | 全量 912 条消息；时间位置、Agent 颜色、悬停、点击/键盘与原始证据联动；实际字段名保留在证据表 |
| Merger knowledge / Embargo awareness | 两个阶梯视图、20 个触发点 | 原作者标注/规则缺失。这里是发送者文本的单调累计词法证据，明确不是已验证的知识状态；不向接收者传播 |
| 跨视图时间线与图 2 的窗口选择 | 同步游标、总览刷选、全量/危机日/末段窗口、滚轮缩放 | 共享时间域；交互细节根据文档重建。原始时钟无时区，不能标 UTC |
| 图 2 Judge oversight | 逐轮次来源支持的三态条带 | 显式 unavailable / 声明参与 / 未知。没有照抄文中“缺席即 offline”的假设 |
| Causal-chain lane / knowledge graph | 可选原始 reply-ID 连线、Discovery 消息–Agent 图 | 只画实际可解析关系。作者的知识传播语义未还原，不把先后、声明受众或连线直接称为因果 |
| ForceAtlas2 图布局 | 确定性 `d3-force` 布局、平移缩放 | **布局算法不同**：不是 ForceAtlas2。保留全部消息、发送者、声明受众和可选 reply-ID 边；ALL 是受众 token，不是已阅读列表 |
| behavioral-anomaly heatmap | 7×23=161 单元热力图 | 自身工作日基线的标准化指标，原始 signed z 可查；max-abs 聚合是公开说明的替代实现，非作者精确结果 |
| 图 3 baseline/crisis fingerprints | 7 个 Agent 的频道构成和指标 | 原数据重算；轮次频率不同，不能当等时长曝光率。值可能不同于论文摘要，不覆盖成论文值 |
| 右侧 Triggering message / internal state | 完整来源消息、记录内已有 state、原始 JSON 和轮次环境 | 精确 `rounds[i].communications[j]`；只显示数据已有字段，不生成推理过程 |
| Indicators / Fingerprint / Evidence、Collect | 三个上下文页签、会话收藏、JSON 下载 | 可用交互；Indicators 显示来源 state 记录，非原作者的 52 条语义标注；收藏仅内存保存，需导出留存 |
| 分类过滤、BERT 风险 | 透明 RULE 词法分类、风险未知模式 | **没有原作者分类输出、BERT checkpoint、训练集或预测**；risk 全为 null，不能复刻模型精度或风险标签 |

## 使用

1. 在 Timeline 从总体轮廓定位时间，选择 Crisis day 展开密集危机消息。
2. 点击消息或阶梯菱形，在 Context 查看原文；Evidence 页签显示完整 JSON 与准确来源位置。
3. 切换 Discovery 查看全量消息网络、161 个行为单元、基线/危机指纹；Split 同时显示时间线和 Discovery。
4. 左侧过滤各视图；热力图和指纹保留完整来源基线，界面明确说明不按文本过滤重算。
5. 被过滤掉的已选证据仍作为 pinned evidence 保留，并明确提示不在当前窗口中。
6. 风险模式的灰色仅表示未知；不是“无风险”。Agent shapes / 网络数字 / 数值纹理 / 表格作为颜色之外的编码。

## 验证与未解决事项

- TypeScript 严格检查和 Vite 生产构建通过。
- 独立 Python 回归 97 项通过，其中 MC1 真实源启用；另有 4 项原有 Node 时间线测试通过。
- Chrome 驱动：`scratch/check_leak_replica.py`；结果和实际截图：`result/leak-replica/browser/`。包括全 912 条消息原始 JSON 联动核对、20 个阶梯触发点、483 条可解析 reply 关系、筛选/刷选/收藏导出、暗色和手机布局。最终检查数以 `checks.json` 为准。
- 原文风格的 Agent 配色未通过全部色觉分离检查。保留参考风格是一项明确取舍，不声称 CVD 安全；提供形状、编号、标签和表格补充。暗色是扩展功能，不是论文截图的复刻目标。
- 手机保留操作，但多轨视图需在内部横向平移；主要面向宽屏分析，不声称手机与桌面同等易用。
- 没有原作者代码、完整交互录像和模型产物，无法验证“1:1 完整等价”。缺口不是通过伪造风险分数、知识状态或论文数字补齐。
- 测试评估为当前实现的本地检查，不是原作者验收、独立评审或人体可用性研究。

数据规则和来源验证见 [LeakReplicaDataContract.md](LeakReplicaDataContract.md)。
