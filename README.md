# Gaobao Advisor（高报）

Evidence-Grounded AI Advisor & Governed Research Agent — 面向中国高考志愿咨询场景的全栈开源**示例**。

[![CI](https://github.com/Xander-Xai/Gaobao-Advisor/actions/workflows/ci.yml/badge.svg?branch=master)](https://github.com/Xander-Xai/Gaobao-Advisor/actions/workflows/ci.yml)
[![CodeQL](https://github.com/Xander-Xai/Gaobao-Advisor/actions/workflows/codeql.yml/badge.svg?branch=master)](https://github.com/Xander-Xai/Gaobao-Advisor/actions/workflows/codeql.yml)
[![Java Services](https://github.com/Xander-Xai/Gaobao-Advisor/actions/workflows/java-services.yml/badge.svg?branch=master)](https://github.com/Xander-Xai/Gaobao-Advisor/actions/workflows/java-services.yml)
[![Version](https://img.shields.io/badge/version-3.4.5-blue.svg)](server/__init__.py)
[![Release](https://img.shields.io/badge/release-v3.4.5-informational.svg)](https://github.com/Xander-Xai/Gaobao-Advisor/releases/tag/v3.4.5)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-blue.svg)](pyproject.toml)
[![License](https://img.shields.io/badge/code-MIT-blue.svg)](LICENSE)
[![Production: HOLD](https://img.shields.io/badge/production-HOLD-orange.svg)](docs/PROJECT_STATUS.md)

[Demo](#product-demo) · [Architecture](#architecture) · [Workflow](#execution-paths) · [Evaluation](#selected-evaluation-results) · [Quick Start](#quick-start) · [Repository Map](#repository-map) · [Docs](#documentation-hub) · [Code of Conduct](CODE_OF_CONDUCT.md) · [License](#license--data-scope)

> **合成演示边界 · 生产状态 `HOLD`**
>
> 仓库随附的招生数据与知识语料均为**合成演示内容**，**不能用于真实志愿决策**。
> 最新已发布 Release 为 [`v3.4.5`](https://github.com/Xander-Xai/Gaobao-Advisor/releases/tag/v3.4.5)（tag 指向 `8ed96f1`，PR `#286`–`#289` 与发布 PR `#290` 已合入 `master`；`CI` [`52346990267`](https://github.com/Xander-Xai/Gaobao-Advisor/actions/runs/52346990267)、`CodeQL` [`52346990354`](https://github.com/Xander-Xai/Gaobao-Advisor/actions/runs/52346990354)、`Java Services` [`52347028597`](https://github.com/Xander-Xai/Gaobao-Advisor/actions/runs/52347028597) 与发布工作流 [`52347615149`](https://github.com/Xander-Xai/Gaobao-Advisor/actions/runs/52347615149) 均已通过，附 Cosign 签名镜像与 CycloneDX SBOM；6 个外部验收 Issue `#104/#147/#204/#216/#219/#220` 保持 `OPEN`）。
> 当前状态以 [`docs/PROJECT_STATUS.md`](docs/PROJECT_STATUS.md) 为准，评测口径以 [`docs/evaluation/INDEX.md`](docs/evaluation/INDEX.md) 为准。

---

## Product Demo

合成数据下的真实页面（非真实用户数据、非生产环境）：

| 对话与推荐 | 数据浏览 | 院校趋势 |
|---|---|---|
| ![chat](docs/images/chat-recommendation.png) | ![data](docs/images/data-overview.png) | ![trend](docs/images/school-trend.png) |

无模型密钥即可本地复现（见 [Quick Start](#quick-start)）。

## Core Capabilities

| 能力 | 设计与边界 |
|---|---|
| **确定性优先咨询** | 录取数字来自结构化 SQL；政策/规则答案来自带引用的检索证据；模型草稿被硬证据门拒绝时退回确定性模板，而不是继续改写。 |
| **语义路由（Jev）** | 配置 `TYPESAFE_API_KEY` 后默认首轮语义分类（TypeSafe Jev `Choice`/`Noul`/`Score` + 代码门控）；超时/异常/低置信/配额拒绝回退确定性七路径，`REFUSE`/`CLARIFY`、Evidence Gate 与研究授权不被覆盖；详见 [路由设计](docs/architecture/jev-routing.md)。 |
| **Evidence Gate** | 子句级数字/实体/来源/结论矛盾校验，具备否定感知；它不是通用语义蕴含，开放结论仍需 Judge/HITL。 |
| **受控复杂研究** | 结构化研究表单 → 服务端确定性自动授权（低风险）或独立运营审批（高风险）→ 私有 Journal / 租约 / CAS → Deep Agents → 受限 Sandbox → 宿主独立 Oracle → 会话所有者私有报告。 |
| **LLM 资源治理** | Redis Lua 共享 RPM/TPM/并发 + TTL 租约 + 任务预算 + usage 观测；所有启用路径经统一 admission seam，预算/配额拒绝时不发起供应商调用。 |
| **Java 数据治理** | 导入 → 校验 → 审核 → 单事务发布；幂等重放、maker-checker、只读 Catalog 读路径。 |
| **可审计评测纪律** | 保留负面/不显著结论，指标强制带 SHA、分母与合成/单次运行限定。 |

**不做什么**：当前没有面向用户的真实志愿清单审核产品；管理端合成决策卡仅用于回归与评测；不宣称生产验证或行业领先。

## Architecture

标准运行时拓扑（合成/实验/可选组件不画作已上线架构；详见 [架构文档](docs/architecture/README.md)）：

```mermaid
flowchart LR
    User[用户] --> Nginx[Nginx]
    Nginx -->|页面资源| Vue[Vue 3 SPA]
    Nginx -->|/api| Gateway[Java Gateway]
    Gateway -->|普通 API / SSE| API[FastAPI]
    Gateway -->|Catalog 与导入治理| Catalog[Java Catalog]
    Nginx -->|/ws| Closed[404]
    API --> Route["classify_chat_request<br/>Jev → deterministic fallback"]
    Route -->|确定性六类| Graph[LangGraph 咨询准备图]
    Route -->|DYNAMIC_RESEARCH| Gate{research_gate}
    Graph --> SQL[结构化 SQL] --> Evidence[Evidence Gate]
    Graph --> RAG[BM25 / 可选 Dense RAG] --> Evidence
    Evidence -->|通过| Persist[持久化] --> SSE[SSE 返回]
    Evidence -->|拒绝| Refuse[确定性模板 / 拒答] --> Persist
    Gate -->|已配置| Form[结构化研究表单] --> Journal[(私有 Research Journal)]
    Journal --> Approval[自动授权 / 独立运营审批] --> Worker[Supervisor Worker]
    Worker --> Harness[Deep Agents] --> Sandbox[受限 Sandbox / 只读 SQL]
    Sandbox --> Oracle[宿主独立 Oracle] --> Report[私有报告]
    API --> MySQL[(MySQL)]
    Catalog --> MySQL
    API --> Redis[(Redis)]
```

### Request Routing（请求路由）

路由由三层构成：**Jev 语义首轮分类 → 确定性七路径 fallback → 代码硬门禁**。设计、请求契约、故障矩阵与运维手册见 [Semantic Request Routing](docs/architecture/jev-routing.md)；决策记录见 [ADR-011](docs/superpowers/adr/ADR-011-default-jev-semantic-routing.md)。

```mermaid
flowchart LR
    Request[POST /api/v1/chat] --> Middleware[Injection scan / sanitize]
    Middleware --> Decide{classify_chat_request}
    Decide -->|no key / disabled / industrial| Rules[classify_request<br/>七路径确定性规则]
    Decide -->|key configured, default-on| Jev["TypeSafe Jev<br/>Choice + Noul + Score"]
    Jev -->|gated pass| Route[Effective route]
    Jev -->|timeout / error / low confidence / quota| Fallback[Fallback]
    Fallback --> Rules
    Rules --> Route
    Route -->|DYNAMIC_RESEARCH| Research[research_gate → structured form]
    Route -->|other six| Graph[LangGraph consultation prep]
    Graph --> Reconcile[Post-graph deterministic reclassify + hard gates]
    Reconcile --> Done[SSE done: route + route_source]
    Research --> Done
```

**七条互斥路径**

| 路径 | 调度行为 | 说明 |
|---|---|---|
| `SQL_FACT` | 确定性咨询图 | 可观测标签；结构化 SQL 事实查询 |
| `POLICY_RAG` | 确定性咨询图 | 可观测标签；政策/规则带引用检索 |
| `PERSONALIZED_GRAPH` | 确定性咨询图 | 可观测标签；结合槽位的个性化咨询 |
| `DETERMINISTIC_STAT` | 确定性咨询图 | 可观测标签；确定性统计分析 |
| `DYNAMIC_RESEARCH` | **改变调度** | 命中复杂研究时进入 `research_gate` 与结构化表单 |
| `CLARIFY` | 确定性咨询图 | 由真实缺失槽位驱动追问（政策问题不强制追问） |
| `REFUSE` | **抑制模型草稿** | RAG 无证据时走 `REFUSE`，不升级为研究 |

**门禁与降级（Guarantees）**

- Jev 只能提交 `SQL_FACT` / `POLICY_RAG` / `DETERMINISTIC_STAT` / `PERSONALIZED_GRAPH` / `DYNAMIC_RESEARCH` 或 `none`；`CLARIFY` / `REFUSE` 由确定性状态与证据门拥有，模型不可选择。
- 代码侧门控：`confidence ≥ 0.85`、`fit ≥ 0.70`、`clarity ≥ 1.0`、超时 `2.5s`；任一不满足、异常、畸形响应、配额/预算拒绝或熔断开路，一律回退确定性路由并标记 `route_source=jev_fallback`。
- 图后硬门禁：确定性 `REFUSE`/`CLARIFY` 终态；语义 `POLICY_RAG` 必须有已核验 RAG 证据，否则 `REFUSE`；语义 `DYNAMIC_RESEARCH` 不在图后引入；研究 gate、安全扫描、授权生命周期与 Evidence Gate 不变。
- Jev 不调用工具、模型或沙箱，不创建 TaskRun，不授予任何权限。调用经 `amodel_call`（`provider=typesafe`, `operation=chat_routing`）与 consultation `TaskBudget` 治理；仅发送用户消息文本与白名单 `scene`，不含 session/token/历史/画像。
- 可观测：SSE `done` 返回 `route`、`route_reason`、`route_source`（`deterministic` / `jev` / `jev_fallback`）；指标 `chat_route_total{path}` 与 `chat_route_source_total{source}`；日志不记录原文、Key 或响应体。

**配置（Configuration）**

| 变量 | 默认 | 说明 |
|---|---|---|
| `TYPESAFE_API_KEY` | 未设置 | 设置后 Jev 默认启用；未设置时零外部调用 |
| `GAOBAO_ROUTING_JEV_ENABLED` | `true` | 显式设为 `false`/`0`/`no`/`off` 关闭；industrial profile 强制禁用 |
| `GAOBAO_ROUTING_JEV_MODEL` | `jev-1.16.0` | 钉住模型版本 |
| `GAOBAO_ROUTING_JEV_TIMEOUT_SECONDS` | `2.5` | 单次请求超时（0.5–10 秒） |
| `GAOBAO_ROUTING_JEV_MIN_CONFIDENCE` | `0.85` | `Choice.confidence` 下限 |
| `GAOBAO_ROUTING_JEV_MIN_FIT` | `0.70` | companion `Noul` 下限 |
| `GAOBAO_ROUTING_JEV_MIN_CLARITY` | `1.0` | `Score` 清晰度下限 |

> Java/工业 profile 的 `/ws` 故意关闭返回 `404`（语音默认 `OFF`），详见 [架构文档](docs/architecture/README.md)。

## Execution Paths

| 维度 | 普通咨询（确定性 LangGraph） | 复杂研究（受控 Deep Agents） |
|---|---|---|
| 触发条件 | 常规咨询与政策问答 | 命中 `DYNAMIC_RESEARCH` 复杂研究意图 |
| 本轮开销 | 安全扫描 → SQL / RAG → Evidence Gate → SSE | **仅做安全扫描并返回表单入口**；不运行 SQL/RAG、模型或付费 Judge |
| 授权机制 | 无需额外审批 | 低风险由服务端确定性策略自动授权并同事务写审计；其余需独立运营审批 |
| 执行引擎 | LangGraph 咨询准备图 | 进程内 Supervisor 领取已批准任务 → Deep Agents → 受限 Sandbox |
| 校验与产物 | Evidence Gate 通过则持久化，拒绝则确定性模板/拒答 | 宿主独立 Oracle 校验 → 会话所有者私有报告 |
| 边界 | 政策/知识问题不因画像不全被强制追问 | 原生 Harness 与合成实验是评测/回归资产，不是第二个默认聊天引擎 |

## Engineering Discipline & Release Supply Chain

- **资源治理单入口**：`server/services/llm_call_guard.py`（`model_call` / `amodel_call`）对 chat、rewrite、summarizer、embedding、voice 统一 admission；工业 profile 强制 Redis/fail-closed。
- **独立校验而非模型自证**：执行后由宿主确定性统计与范围/摘要校验；模型输出不是完成凭据。
- **数据与上下文分层**：SQL/已校验来源是事实唯一权威；会话历史、摘要、偏好是低信任上下文。语义长期记忆默认 **OFF**（真实 A/B 无稳定增益，输入 token 约 +37%）。
- **失败即降级**：Redis/供应商异常按 profile 契约 fail-closed 或确定性降级，不伪造结果或进度。
- **测试分层**：确定性测试与真实基础设施/SDK/付费模型测试分层；真实模型测试不强制进入每次 PR 常规门禁。
- **Release `v3.4.5` 供应链保障**：
  - 签名镜像：`ghcr.io/xander-xai/gaobao-advisor@sha256:c9c2f05873a7e2b6a2a1993bcfdd366ea606141520311447ae92020e9de890e6`（Cosign keyless OIDC；Trivy `HIGH`/`CRITICAL` 门禁通过）
  - CycloneDX SBOM：`sbom-8ed96f1e9207bb067ee0fd7e4ecd30c4a257e486.json`（当前工作流不生成 SLSA provenance attestation）
  - 依赖锁定与基础镜像：`requirements.lock` 全量哈希锁定（2,820 条 SHA-256 哈希），`python:3.11-slim` 基础镜像 digest 锁定（PR `#288`）

## Selected Evaluation Results

> 合成、单次、非独立盲审。完整口径、原始回执与反面结论见 [`docs/evaluation/INDEX.md`](docs/evaluation/INDEX.md)。禁止把下列数字表述为真实招生准确率、生产验证或人工盲审。

| 能力 | 关键结果（含分母） | 边界 |
|---|---|---|
| 冻结 22 例困难集（干净 `d0528b8`） | 默认配置 **22/22**（30 calls / 93.9s）；模型路径消融 22/22、首过 16/18、90 calls / 298.9s | 冻结回归成功率；`90→30` 与 `298.9→93.9s` 是 **路由/串行墙钟**成本轴，不是准确率；`independence=false` |
| Evidence Gate | 32 确定性探针：应接受误杀 **0/17**、应拒绝误放 **0/15**；16 候选 16/16 正确、误放 **N/A（无错误候选）** | 未验证错误拦截；规则级，不是通用事实核验 |
| Deep Agents 受控研究 | 6 范围 **3 完整 / 2 部分 / 1 预期拒答**；12 正式 10/1/1 | 结构化范围内相对固定 Workflow **无准确率/契约优势**，成本更高；预期拒答底层状态 `FAILED(no_admission_history)` |
| 30 例合成 holdout（诊断） | 系统 **23/30**；模型路径首过 9/17；拒答 6/8 | dirty 诊断，非干净 master、非准确率；含 holdout 污染说明 |
| Context / Skills / Memory | Context -7.87%（`NOT_ESTABLISHED`；另一次 +3.0%）；Skills 7/8→8/8（约 4.8× token，另一次 0/8）；Memory 无稳定增益 | 单次/合成/私有回执，不作为通用收益结论 |

## Quick Start

### 1. 无模型密钥的全栈演示（推荐）

需要 Python 3.11+、Docker Engine 与 Docker Compose v2.24+。包含 Java Gateway/Catalog、FastAPI、Vue、MySQL、Redis 与质检 Worker；合成数据，无需 API Key。

```bash
git clone https://github.com/Xander-Xai/Gaobao-Advisor.git
cd Gaobao-Advisor
python -m pip install -e .
GAOBAO_ADMIN_PASSWORD='choose-a-strong-password' python scripts/setup_full_env.py
python scripts/compose_standard.py --project-name gaobao-demo up --build -d
curl -fsS http://localhost/api/v1/health
```

| 服务 | 地址 |
|---|---|
| Web 应用 | <http://localhost> |
| 数据浏览器 | <http://localhost/data> |
| 运营工作台 | <http://localhost/admin> |
| 健康状态 / OpenAPI | `/api/v1/health` · `/docs` |

健康状态应标记 `SYNTHETIC_DEMO`；无模型密钥时普通咨询使用确定性模板并显式降级。停止：`python scripts/compose_standard.py --project-name gaobao-demo down`。

### 2. 本地 Python/SQLite + Vue 开发模式

```bash
python -m venv .venv && source .venv/bin/activate
python -m pip install -e '.[dev]'
python -m scripts.seed_demo_data --db data/demo.db --reset
export DATABASE_URL=sqlite:///data/demo.db LLM_API_KEY='...' LLM_BASE_URL='https://api.example.com/v1' LLM_MODEL='...'
uvicorn server.main:app --reload
```

前端另开终端 `cd frontend && npm ci && npm run dev`。复杂研究使用独立 `RESEARCH_LLM_*` 变量。**不要把 Key 写入 shell 历史、截图、日志或仓库。**

> 语义路由：本地 `.env` 配置 `TYPESAFE_API_KEY` 后 Jev 默认生效（仅发送消息文本与白名单 scene）；不需要时保持为空，或显式设置 `GAOBAO_ROUTING_JEV_ENABLED=false`。

### 3. 研究契约回归测试（无外部模型调用）

```bash
# 复现路由、能力门、授权审计、会话隔离、幂等与私有报告契约
python -m pytest tests/test_research_default_governance.py tests/test_chat_research_runs.py -q --no-cov
```

这些测试用隔离数据库与确定性回执验证**契约**，不是真实 Deep Agents 模型表现或生产 UAT。工业部署是**候选合同**，须先满足数据来源/隐私/TLS/凭据/备份/可用性门禁，见 [工业发布契约](docs/architecture/industrial-release-contract.md)。

## Repository Map

| 目录 | 职责 |
|---|---|
| `server/` | FastAPI、LangGraph、受控研究、Evidence Gate、资源治理、可观测性 |
| `java-services/` | Gateway 与 Catalog（只读目录 + 导入治理事务发布） |
| `frontend/` | Vue 3 + Vite（对话 / 数据浏览 / 运营工作台） |
| `db/` `migrations/` | 数据模型与 Alembic 迁移 |
| `scripts/` | 运维、校验、演示与基准脚本（生命周期索引见 [`scripts/README.md`](scripts/README.md)） |
| `tests/` `benchmarks/` `artifacts/` | 正式回归、评测框架、冻结证据（合成/实验与正式边界见架构文档） |
| `legacy/` | 历史代码；注意 `legacy/gaokao_data.py` 仍是**活 SQL 访问层** |

四条核心源码阅读路径（普通 Chat、Research、Java 导入、Governor/Context）见 [架构文档](docs/architecture/README.md) 与 [正式/实验边界](docs/architecture/formal-vs-labs.md)。

## Documentation Hub

| 分类 | 文档 | 说明 |
|---|---|---|
| **Start Here** | [`docs/README.md`](docs/README.md) | 文档总导航 |
| | [`docs/PROJECT_STATUS.md`](docs/PROJECT_STATUS.md) | 实现、验收与生产状态的单一当前状态账本 |
| | [`docs/evaluation/INDEX.md`](docs/evaluation/INDEX.md) | 单一指标/证据索引（当前 vs 历史回执） |
| | [`TUTORIAL.md`](TUTORIAL.md) · [`docs/FAQ-TROUBLESHOOTING.md`](docs/FAQ-TROUBLESHOOTING.md) | 零密钥上手教程与故障排查 |
| **Architecture & Contracts** | [`docs/architecture/README.md`](docs/architecture/README.md) · [`formal-vs-labs.md`](docs/architecture/formal-vs-labs.md) | 架构、模块职责与正式/实验边界 |
| | [`docs/architecture/jev-routing.md`](docs/architecture/jev-routing.md) | Jev 语义路由设计：请求契约、门控/降级矩阵、可观测性与回滚 |
| | [`docs/admissions-research-taskrun.md`](docs/admissions-research-taskrun.md) · [`docs/java-microservices.md`](docs/java-microservices.md) | 复杂研究 TaskRun 与 Java 微服务契约 |
| | [`docs/architecture/industrial-release-contract.md`](docs/architecture/industrial-release-contract.md) | 工业部署候选合同与发布门禁 |
| **Operations & Release** | [`scripts/README.md`](scripts/README.md) · [`CHANGELOG.md`](CHANGELOG.md) | 50 个脚本生命周期索引与版本变更记录 |
| | [`CONTRIBUTING.md`](CONTRIBUTING.md) | 开发、测试与提交流程 |
| **Governance, Legal & Security** | [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md) · [`SECURITY.md`](SECURITY.md) | 行为准则与私密漏洞上报 |
| | [`PRIVACY.md`](PRIVACY.md) · [`DATA_LICENSE.md`](DATA_LICENSE.md) | 隐私边界与数据许可/来源溯源 |
| | [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md) · [`LICENSE`](LICENSE) | 第三方声明与 MIT 代码许可 |

## License & Data Scope

代码采用 [MIT License](LICENSE)。**当前 tree 的演示数据是合成内容**；历史提交/隔离评测资产可能含第三方衍生数据，其再分发权利未经验证（见 [DATA_LICENSE.md](DATA_LICENSE.md) / [SECURITY.md](SECURITY.md) / Issue #58），不授予任何再分发权利。MIT 代码许可不授予导入的第三方招生数据或语料的权利。生产验收仍为 **HOLD**。
