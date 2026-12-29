# TradeRelay 学习路线（LangGraph · 弹性周期版）

围绕 **LangGraph 多 Agent 编排** 与 **企业级后端工程** 推进 TradeRelay 项目。硬件（ESP32 / 小智语音）暂缓至选修里程碑 **M6**，不阻塞核心后端学习与开发。

为了适配波动的学习时间，取消固定周数倒计时，改用 **里程碑（M0–M6）+ 原子任务块（每块 1–2 小时可独立闭环）**。每次有空只推进 1 个任务块，跑通测试后打勾并 `git commit`。

> **重点投入建议**：面试真正拉开差距的是 **M3（多 Agent 协作与原生 HITL 审批）** 和 **M4（企业级后端工程）**——你能讲清楚为什么拆多 Agent、状态机如何流转与挂起恢复，以及如何保证企业业务数据的幂等与可靠性。

## 总体路线

```text
M0 工程骨架与评测契约
  ↓
M1 ERPNext 业务底座与适配层
  ↓
M2 LangGraph 单 Agent 基线（对照组）
  ↓
M3 LangGraph 多 Agent 协作与原生 HITL 审批  【核心壁垒 ①】
  ↓
M4 企业级后端工程（持久化 / 幂等 / 重试 / 追踪 / 故障恢复） 【核心壁垒 ②】
  ↓
M5 对比评测与简历项目包装（Web / API 演示闭环）
  ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
M6（暂缓/选修）ESP32 小智语音网关接入（硬件学完后即插即用，不改核心业务）
```

---

## M0：工程骨架与数据契约

先把项目架子、数据契约、固定测试用例和离线假模型搭好，保证后续每个模块都能低成本回归验证。

- [ ] **块 0.1**：初始化 Python 项目（`uv` + Python 3.10 + FastAPI + LangGraph + pytest + ruff），规划 `src/trade_relay/` 目录（`api/`、`agents/`、`erp_adapter/`、`schemas/`），提供 `/health` 入口与 `.env.example`。
- [ ] **块 0.2**：用 Pydantic 定义核心业务契约（`SessionInput`、`InquirySpec`、`SkuCandidate`、`QuoteLineItem`、`QuoteDraft`、`ApprovalDecision`、`EvalCase`），并建立 9 类固定评测集 `eval/eval_cases.json`。
- [ ] **块 0.3**：实现 `FakeLLM`（支持顺序响应、关键词匹配、`with_structured_output` 校验、Token 统计与故障注入）及内存版 `InMemoryMockERPAdapter` 测试夹具，确保单测离线可跑且不产生 API 费用。

## M1：ERPNext 业务底座与适配层

做出真实可用的企业数据源，并把 ERP API 隔离在纯 Python 适配层中（不掺杂任何 LLM 逻辑）。

- [ ] **块 1.1**：用 Docker Compose 部署本地 ERPNext，配置最小权限 API Key / Secret，理清 Frappe DocType 与权限模型。
- [ ] **块 1.2**：录入外贸测试数据：`Item`（含相似 SKU、不同 MOQ）、`Item Price`（含多币种 / 缺价格）、`Stock`（含库存不足）、`Customer / Lead`；刻意留空部分交期字段。
- [ ] **块 1.3**：封装 `erp_adapter` 实现 `ERPAdapterProtocol`：查商品、查价目表、查库存、创建 `Draft` 报价单 4 个纯 Python 函数。
- [ ] **块 1.4**：为 `erp_adapter` 补齐单元测试，验证字段映射与**库存 ≠ 交期**原则（无交期显式返回 `None`）。
- **参考资料**：[ERPNext 源码](https://github.com/frappe/erpnext) ｜ [报价单文档](https://docs.frappe.io/erpnext/quotation) ｜ [产品价格](https://docs.frappe.io/erpnext/item-price) ｜ [库存报表](https://docs.frappe.io/erpnext/stock-level-report)

## M2：LangGraph 入门与单 Agent 基线

吃透 LangGraph 基础原语，并做出用于最终对比实验的“单 Agent 对照组”。

- [ ] **块 2.1**：学习 LangGraph 核心原语（`StateGraph`、`TypedDict`/Pydantic State、Nodes、Edges、`ToolNode`、Structured Output），并精读 `openai-cs-agents-demo` Python 后端的工具定义与 Guardrails 设计。
- [ ] **块 2.2**：将 M1 的 ERP 工具接入单 Agent 图，跑通纯文本多语言询价 → 缺项追问 → 查 ERP → 返回报价草案。
- [ ] **块 2.3**：加入确定性护栏：金额计算与 MOQ 校验走代码不靠 LLM、工具白名单、禁止在无 ERP 返回时编造价格或交期。
- [ ] **块 2.4**：用 `eval/eval_cases.json` 跑一遍单 Agent 并记录基线表现，沉淀它容易出错的场景作为 M3 拆分的依据。

## M3：LangGraph 多 Agent 协作与人工审批（核心壁垒 ①）

把单 Agent 升级为职责清晰、状态显式、可挂起等待人工审批的多 Agent 状态机。

- [ ] **块 3.1**：精读 [OpenAI Realtime Agents](https://github.com/openai/openai-realtime-agents) 的 Chat-Supervisor 与 Sequential Handoff 模式，参考 `RFQ-Agent` 设计显式状态机：`收集需求 → 查询 → 草拟 → 校验 → 待审核 → 保存/完成`（含 `补问 / 重试 / 转人工` 分支）。
- [ ] **块 3.2**：实现 **Supervisor 路由节点**（`add_conditional_edges`）：简单问题直接回复；复杂询价按依赖决定顺序或并行执行（如独立查询价格与库存）。
- [ ] **块 3.3**：实现 **Product Agent**（查目录、处理 SKU 歧义并给出匹配依据）与 **Quotation Agent**（查价目表、库存、MOQ，生成带来源的报价草案）。
- [ ] **块 3.4**：实现 **Review Agent + 确定性规则校验器**（拦截缺项、币种错误、超限折扣、交期未知，决定回环补问还是标红转审）。
- [ ] **块 3.5**：使用 LangGraph **`Checkpointer` + `interrupt()` / `Command(resume=...)`** 实现原生人工审批挂起——审批通过后恢复执行 **Business Agent** 写线索和跟进任务；驳回则终止且不写正式单据。
- [ ] **块 3.6**：编写纯文本端到端集成测试，覆盖正常询价、SKU 歧义、缺失规格、库存不足、无交期、币种错误、拒绝审批 7 类场景。

## M4：企业级后端工程与故障恢复（核心壁垒 ②）

把本地跑通的 LangGraph 改造成断电、超时、重试都不会产生脏数据的企业级服务。

- [ ] **块 4.1（状态持久化）**：将 LangGraph Checkpointer 接入真实数据库（如 SQLite / PostgreSQL），验证服务重启后能按 `thread_id` 完整恢复会话与待审批任务。
- [ ] **块 4.2（FastAPI 入口与异步化）**：基于 `SessionInput` 暴露标准会话、状态查询、审批提交 API（为未来 M6 ESP32 接入预留统一边界）；耗时查询异步化避免阻塞。
- [ ] **块 4.3（超时、重试与幂等）**：对 ERPNext 与 LLM 调用配置明确超时与指数退避重试；给创建报价草案与写线索加上 **`idempotency_key` 幂等键**，杜绝重试或重复提交造成的重复单据。
- [ ] **块 4.4（极简审批后台）**：实现轻量 Web 管理页，展示对话摘要、报价草案、ERP 数据来源、风险提示以及批准/驳回操作，跑通人机协作闭环。
- [ ] **块 4.5（可观测性与故障演练）**：贯通 `trace_id / thread_id` 结构化日志（记录节点耗时、Token、工具入参出参、状态跃迁，可选接 LangSmith/OTel）；编写自动化故障测试，模拟 **ERP 超时、Agent 中断恢复、并发重复提交**。

## M5：对比评估与项目包装

用实测数据和可复现交付物完成简历与面试包装。

- [ ] **块 5.1**：在统一的 9 类评测集上对比 M2（单 Agent）与 M3+M4（多 Agent + 工程保障）的任务成功率、字段准确率 / 零幻觉率、p50 / p95 延迟、Token 成本、异常恢复率与重复写入次数，生成真实测试报告。
- [ ] **块 5.2**：导出 LangGraph 状态图，完善架构图、一键 `docker-compose.yml` 与 README（讲清拆分动机、状态机与幂等设计、实测数据及局限性）。
- [ ] **块 5.3**：录制 2–3 分钟端到端演示视频（Web 询价 → 多 Agent 追踪 → 人工审批 → ERPNext 可追溯单据），整理高频面试深挖问答。

## M6（暂缓 / 选修）：ESP32 实时语音网关接入

等硬件与小智链路学完后再启动；仅需新增 `voice_gateway` 对接 M4 既有的 `SessionInput` 流式接口，不必改动 M0–M5 核心业务逻辑。

- [ ] **块 6.1**：复习 `xiaozhi-esp32-server` 的通信协议、ASR、TTS、流式输出与打断机制。
- [ ] **块 6.2**：实现语音网关桥接层（前台低延迟口头安抚 + 后台异步调度 Supervisor + 打断取消旧任务防污染）。

---

## 贯穿全流程的 9 类固定评测集（`eval/eval_cases.json`）

| 测试用例 | M0（契约） | M1（ERP 数据） | M2（单 Agent） | M3（多 Agent） | M4（工程可靠） | M5（对比评估） |
| --- | :---: | :---: | :---: | :---: | :---: | :---: |
| 1. 正常英文询价 | 定义用例 | 造商品/价格 | 跑通基线 | 协作闭环 | 全链路 Trace | 对比成功率/耗时 |
| 2. SKU 歧义 | 定义用例 | 造相似 SKU | 记录基线 | Product 澄清 | — | 对比误选率 |
| 3. 缺失规格 | 定义用例 | — | 追问补全 | Review 补问 | — | 对比轮次/成本 |
| 4. 库存不足 | 定义用例 | 造低库存 | 记录基线 | Quotation 标风险 | — | 对比规则遵守率 |
| 5. 无交期数据 | 定义用例 | 留空交期 | 禁止编造 | 标记待确认 | — | 对比幻觉率 |
| 6. 币种不匹配 | 定义用例 | 造单币种 | 护栏校验 | 规则校验拦截 | — | 对比计算零误差 |
| 7. 重复请求 | 定义用例 | — | — | — | **幂等键防重** | 验证重复写入=0 |
| 8. ERP 超时 | 定义用例 | — | — | 降级分支 | **重试 + 恢复** | 验证恢复成功率 |
| 9. 拒绝审批 | 定义用例 | — | — | 终止不发正式报价 | **审批状态留痕** | 验证零越权写库 |

---

## 适配“时间波动”的 3 个防断片习惯

1. **只靠一张清单控进度**：每次开工只挑 1 个未勾选的原子任务块，做完验证、打勾并提交。
2. **用测试当记忆存档**：隔了一两周回来时，先跑 `uv run pytest -v` 并看最近 2 条 `git log`，5 分钟就能无缝恢复上下文。
3. **前置预留语音边界**：会话入口统一使用 `SessionInput(session_id, text, language, channel, cancel_token)`，未来接 Web 还是 ESP32 都走同一套后端。

---

## Git 分支管理规范

保持 `main` 分支资料最新、成品代码干净且随时可展示：

- **`main`（资料与成品主干）**：存放项目资料、立项文档、学习路线（`docs/`）以及经过验收的成品代码；资料和学习安排直接维护在 `main`，保证随时切分支都能拿到最新文档。
- **`feat/m<N>-<topic>`（里程碑分支）**：所有里程碑的实现代码与学习代码都在对应分支开发，验收通过后再合入 `main` 并打 Tag（如 `v0.1-m0`）：
  - `feat/m0-skeleton`：工程骨架与数据契约
  - `feat/m1-erp-adapter`：ERPNext 业务底座与适配层
  - `feat/m2-single-agent`：LangGraph 单 Agent 基线
  - `feat/m3-multi-agent`：多 Agent 协作与原生 HITL 审批
  - `feat/m4-enterprise-backend`：企业级后端工程与故障恢复
  - `feat/m5-eval-and-docs`：对比评估与项目包装
  - `feat/m6-esp32-voice`：ESP32 实时语音网关接入（选修）
- **`exp/<topic>`（实验沙箱分支）**：语法练习与临时试错沙箱分支，随时可丢弃，不合入 `main`。

里程碑验收后合入 `main` 的标准命令：

```powershell
git checkout main
git merge --no-ff feat/m0-skeleton
git tag v0.1-m0
```
