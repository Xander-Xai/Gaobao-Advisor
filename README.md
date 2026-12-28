# Gaobao Advisor（高报）

Evidence-Grounded AI Advisor & Governed Research Agent — 面向中国高考志愿咨询场景的全栈开源**示例**。

[![CI](https://github.com/Xander-Xai/Gaobao-Advisor/actions/workflows/ci.yml/badge.svg?branch=master)](https://github.com/Xander-Xai/Gaobao-Advisor/actions/workflows/ci.yml)
[![CodeQL](https://github.com/Xander-Xai/Gaobao-Advisor/actions/workflows/codeql.yml/badge.svg?branch=master)](https://github.com/Xander-Xai/Gaobao-Advisor/actions/workflows/codeql.yml)
[![Version](https://img.shields.io/badge/version-3.4.4%20merged%20not%20released-blue.svg)](server/__init__.py)
[![Release](https://img.shields.io/badge/release-v3.4.3-informational.svg)](https://github.com/Xander-Xai/Gaobao-Advisor/releases/tag/v3.4.3)
[![License](https://img.shields.io/badge/code-MIT-blue.svg)](LICENSE)
[![Python 3.11](https://img.shields.io/badge/Python-3.11-blue.svg)](pyproject.toml)

> 仓库随附的招生数据与知识语料均为**合成演示内容**，**不能用于真实志愿决策**。
> 真实数据授权、独立人工 Gold、生产 UAT 与 SLO 均未完成，生产状态为 **HOLD**；
> 代码版本 `3.4.4` 已合入默认分支但尚未发布，最新已发布 Release 为 `v3.4.3`。
> 默认分支当前基线为 `master` `5d52525`（PR `#278`–`#283` 已合入：依赖安全整改移除 `orjson` 并提高最低支持版本至 Python 3.11、移除未发货遗留 Streamlit 后台及 `legacy/agent.py`、前端依赖更新；CI `52149716659` 全部 12 项与 CodeQL `52149716665` 均为 `success`）。2026-12-28 十八维工程收尾整改位于独立分支 `closeout/engineering-delivery-20261228`（待合入 PR 与精确 SHA CI 复验）；当前状态以 [`docs/PROJECT_STATUS.md`](docs/PROJECT_STATUS.md) 为准，评测口径以
> [`docs/evaluation/INDEX.md`](docs/evaluation/INDEX.md) 为准。

## Product Demo

合成数据下的真实页面（非真实用户数据、非生产环境）：

| 对话与推荐 | 数据浏览 | 院校趋势 |
|---|---|---|
| ![chat](docs/images/chat-recommendation.png) | ![data](docs/images/data-overview.png) | ![trend](docs/images/school-trend.png) |

无模型密钥即可本地复现（见 [Quick Start](#quick-start)）。

## 核心能力

- **确定性优先咨询**：录取数字来自结构化 SQL；政策/规则答案来自带引用的检索证据；模型草稿被硬证据门拒绝时退回确定性模板，而不是继续改写。
- **Evidence Gate**：子句级数字/实体/来源/结论矛盾校验，具备否定感知；它不是通用语义蕴含，开放结论仍需 Judge/HITL。
- **受控复杂研究**：结构化研究表单 → 服务端确定性自动授权（低风险）或独立运营审批（高风险）→ 私有 Journal / 租约 / CAS → Deep Agents → 受限 Sandbox → 宿主独立 Oracle → 会话所有者私有报告。
- **LLM 资源治理**：Redis Lua 共享 RPM/TPM/并发 + TTL 租约 + 任务预算 + usage 观测；所有启用路径经统一 admission seam，预算/配额拒绝时不发起供应商调用。
- **Java 数据治理**：导入 → 校验 → 审核 → 单事务发布；幂等重放、maker-checker、只读 Catalog 读路径。
- **可审计评测纪律**：保留负面/不显著结论，指标强制带 SHA、分母与合成/单次运行限定。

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
    API --> Route{classify_request}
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

七条互斥路径 `SQL_FACT / POLICY_RAG / PERSONALIZED_GRAPH / DETERMINISTIC_STAT / DYNAMIC_RESEARCH / CLARIFY / REFUSE`；
**只有 `DYNAMIC_RESEARCH` 改变调度**，`REFUSE` 抑制模型草稿，其余主要是可观测标签；`CLARIFY` 由真实缺失槽位驱动。
RAG 无证据时走 `REFUSE`，不会升级为研究。Java/工业 profile 的 `/ws` 故意关闭（语音默认 OFF），详见架构文档。

## Governed Agent Workflow

**普通咨询（确定性 LangGraph）**：安全扫描 → 意图/七路径分类 → SQL / RAG → Evidence Gate → 通过则持久化，拒绝则确定性模板或拒答 → SSE 返回已持久化答复。政策/知识问题不因画像不全被强制追问。

**复杂研究（受控 Deep Agents）**：命中研究意图时 Chat 只做安全扫描并显示表单入口，**该轮不运行 SQL/RAG、模型或付费 Judge**；提交请求仍不启动模型。标准运行时在授权数据、模型、固定 Sandbox 镜像与审批策略就绪后默认开放；低风险范围由服务端确定性策略自动授权并同事务写审计，其余保留独立运营审批。进程内 Supervisor 只领取已批准任务，保留租约/隔离/超时契约。原生 Harness 与合成实验是评测/回归资产，不是第二个默认聊天引擎。

## Engineering Highlights

- **资源治理单入口**：`server/services/llm_call_guard.py`（`model_call` / `amodel_call`）对 chat、rewrite、summarizer、embedding、voice 统一 admission；工业 profile 强制 Redis/fail-closed。
- **独立校验而非模型自证**：执行后由宿主确定性统计与范围/摘要校验；模型输出不是完成凭据。
- **数据与上下文分层**：SQL/已校验来源是事实唯一权威；会话历史、摘要、偏好是低信任上下文。语义长期记忆默认 **OFF**（真实 A/B 无稳定增益，输入 token 约 +37%）。
- **失败即降级**：Redis/供应商异常按 profile 契约 fail-closed 或确定性降级，不伪造结果或进度。
- **测试边界**：确定性测试与真实基础设施/SDK/付费模型测试分层；真实模型测试不强制进入每次 PR 常规门禁。

## Selected Evaluation Results（合成、单次、非独立盲审）

完整口径、原始回执与反面结论见 [`docs/evaluation/INDEX.md`](docs/evaluation/INDEX.md)。禁止把下列数字表述为真实招生准确率、生产验证或人工盲审。

| 能力 | 关键结果（含分母） | 边界 |
|---|---|---|
| 冻结 22 例困难集（干净 `d0528b8`） | 默认配置 **22/22**（30 calls / 93.9s）；模型路径消融 22/22、首过 16/18、90 calls / 298.9s | 冻结回归成功率；`90→30` 与 `298.9→93.9s` 是 **路由/串行墙钟**成本轴，不是准确率；`independence=false` |
| Evidence Gate | 32 确定性探针：应接受误杀 **0/17**、应拒绝误放 **0/15**；16 候选 16/16 正确、误放 **N/A（无错误候选）** | 未验证错误拦截；规则级，不是通用事实核验 |
| Deep Agents 受控研究 | 6 范围 **3 完整 / 2 部分 / 1 预期拒答**；12 正式 10/1/1 | 结构化范围内相对固定 Workflow **无准确率/契约优势**，成本更高；预期拒答底层状态 `FAILED(no_admission_history)` |
| 30 例合成 holdout（诊断） | 系统 **23/30**；模型路径首过 9/17；拒答 6/8 | dirty 诊断，非干净 master、非准确率；含 holdout 污染说明 |
| Context / Skills / Memory | Context -7.87%（NOT_ESTABLISHED；另一次 +3.0%）；Skills 7/8→8/8（约 4.8× token，另一次 0/8）；Memory 无稳定增益 | 单次/合成/私有回执，不作为通用收益结论 |

## Quick Start

### 无模型密钥的全栈演示（推荐）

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

### 可选真实模型开发模式

```bash
python -m venv .venv && source .venv/bin/activate
python -m pip install -e '.[dev]'
python -m scripts.seed_demo_data --db data/demo.db --reset
export DATABASE_URL=sqlite:///data/demo.db LLM_API_KEY='...' LLM_BASE_URL='https://api.example.com/v1' LLM_MODEL='...'
uvicorn server.main:app --reload
```

前端另开终端 `cd frontend && npm ci && npm run dev`。复杂研究使用独立 `RESEARCH_LLM_*` 变量。**不要把 Key 写入 shell 历史、截图、日志或仓库。**

### 研究契约与工业候选

```bash
# 无外部模型调用即可复现路由、能力门、授权审计、会话隔离、幂等与私有报告契约
python -m pytest tests/test_research_default_governance.py tests/test_chat_research_runs.py -q --no-cov
```

这些用隔离数据库与确定性回执验证**契约**，不是真实 Deep Agents 模型表现或生产 UAT。工业部署是**候选合同**，须先满足数据来源/隐私/TLS/凭据/备份/可用性门禁，见 [工业发布契约](docs/architecture/industrial-release-contract.md)。

## Repository Map

| 目录 | 职责 |
|---|---|
| `server/` | FastAPI、LangGraph、受控研究、Evidence Gate、资源治理、可观测性 |
| `java-services/` | Gateway 与 Catalog（只读目录 + 导入治理事务发布） |
| `frontend/` | Vue 3 + Vite（对话 / 数据浏览 / 运营工作台） |
| `db/` `migrations/` | 数据模型与 Alembic 迁移 |
| `tests/` `benchmarks/` `artifacts/` | 正式回归、评测框架、冻结证据（合成/实验与正式边界见架构文档） |
| `legacy/` | 历史代码；注意 `legacy/gaokao_data.py` 仍是**活 SQL 访问层** |

四条核心源码阅读路径（普通 Chat、Research、Java 导入、Governor/Context）见 [架构文档](docs/architecture/README.md) 与 [正式/实验边界](docs/architecture/formal-vs-labs.md)。

## Documentation

- [当前实现、验收与生产状态](docs/PROJECT_STATUS.md)
- [评测指标与证据索引](docs/evaluation/INDEX.md)
- [架构与模块职责](docs/architecture/README.md) · [正式/实验边界](docs/architecture/formal-vs-labs.md)
- [复杂研究 TaskRun](docs/admissions-research-taskrun.md) · [Java 微服务](docs/java-microservices.md)
- [工业发布契约](docs/architecture/industrial-release-contract.md) · [开发与贡献](CONTRIBUTING.md) · [FAQ](docs/FAQ-TROUBLESHOOTING.md)
- [安全政策](SECURITY.md) · [隐私边界](PRIVACY.md) · [变更记录](CHANGELOG.md)

## License & Data Scope

代码采用 [MIT License](LICENSE)。**当前 tree 的演示数据是合成内容**；历史提交/隔离评测资产可能含第三方衍生数据，其再分发权利未经验证（见 [DATA_LICENSE.md](DATA_LICENSE.md) / [SECURITY.md](SECURITY.md) / Issue #58），不授予任何再分发权利。MIT 代码许可不授予导入的第三方招生数据或语料的权利。生产验收仍为 **HOLD**。
