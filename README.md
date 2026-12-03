# Gaobao Advisor｜高考志愿智能顾问

[![CI](https://github.com/Xander-Xai/Gaobao-Advisor/actions/workflows/ci.yml/badge.svg?branch=master)](https://github.com/Xander-Xai/Gaobao-Advisor/actions/workflows/ci.yml)
[![CodeQL](https://github.com/Xander-Xai/Gaobao-Advisor/actions/workflows/codeql.yml/badge.svg?branch=master)](https://github.com/Xander-Xai/Gaobao-Advisor/actions/workflows/codeql.yml)
[![MIT License](https://img.shields.io/badge/code-MIT-blue.svg)](LICENSE)
[![Python 3.10–3.11](https://img.shields.io/badge/Python-3.10%E2%80%933.11-blue.svg)](pyproject.toml)
[![Vue 3](https://img.shields.io/badge/Frontend-Vue%203-42b883.svg)](frontend/package.json)

Gaobao Advisor（高报）是一个面向中国高考志愿咨询场景的全栈开源示例：它把结构化招生数据、可追溯证据、受约束的咨询工作流与人工审批后的复杂研究连接起来。Agent 用于处理多轮上下文和受控研究任务；录取事实仍以经过来源登记和校验的数据为准。仓库随附的招生数据与知识语料均为合成演示内容，**不能用于真实志愿决策**。

## 五分钟走查（镜像就绪后，无需模型 Key）

在检出目录运行（Python 3.10/3.11、Docker Compose v2.24+；首次构建另计）：

```bash
python -m pip install -e .
python scripts/setup_full_env.py
GAOBAO_HTTP_PORT=18080 python scripts/compose_standard.py --project-name gaobao-demo up --build -d
```

1. 打开 `http://localhost:18080/data`，在“招生历史查询”选择“示例省·甲 / 物理类”，年份留空，查询、加载更多并核对“来源”。
2. 打开 `http://localhost:18080/`，问“平行志愿的投档规则是什么？”，查看引用和无 Key 降级提示。

**职责**：Vue 展示，Gateway 路由，Java Catalog 只读查 MySQL，FastAPI/LangGraph 负责普通咨询与证据，独立审批后的研究由 Worker 完成。FastAPI OpenAPI **不含** Java Catalog。

[贡献指引](CONTRIBUTING.md) · [干净环境复现证据](docs/validation/demo-closeout-20261202.md) · [当前验收状态](docs/PROJECT_STATUS.md) · [Java Catalog 契约](docs/java-microservices.md)

## 你可以做什么

- 进行多轮志愿咨询，查询院校、专业、历史录取数据与招生计划。
- 在知识检索有依据时查看来源；缺证据、数据或检索资产异常时明确降级或拒答。
- 通过 Vue 数据浏览器查看演示数据，并用 Java Catalog 的只读接口按省份、年份、科类和分数/位次筛选招生历史；通过运营工作台管理质检任务和审核。
- 在显式启用的非生产环境中提交结构化复杂研究请求；请求属于会话所有者，进入独立审批与私有任务流程，完成后仅返回经过校验的汇总报告。
- 用合成基准、独立数据 Oracle 和集成测试检查执行边界，而不把合成结果当作真实模型质量或招生效果。
- 当前没有面向用户的真实志愿清单审核入口；管理端合成决策卡仅用于规则回归与评测，不构成个人方案审核或录取建议。

## 架构

```mermaid
flowchart LR
    User[用户] --> Vue[Vue 3 SPA]
    Vue --> Nginx[Nginx]
    Nginx --> Gateway[Java Gateway]
    Gateway -->|普通 API / SSE| API[FastAPI]
    Gateway -->|只读目录| Catalog[Java Catalog]
    Nginx -->|WebSocket| API

    API --> Route{确定性意图路由}
    Route -->|普通咨询| Graph[LangGraph 咨询准备图]
    Graph --> SQL[结构化 SQL 查询]
    Graph --> RAG[BM25 / 可选 Dense RAG]
    SQL --> Evidence[来源与质量校验]
    RAG --> Evidence
    Evidence --> Persist[持久化最终答复]
    Persist -->|SSE| Vue
    Route -->|复杂研究提示| Form[结构化研究表单]
    Form -->|会话 Bearer / 幂等请求| Journal[(私有 Research Journal)]
    Operator[独立运营审批] --> Journal
    Journal --> Worker[受控 Worker]
    Worker --> Harness[Deep Agents Harness]
    Harness --> ReadSQL[授权只读招生数据]
    Harness --> Sandbox[按需受限分析 Sandbox]
    ReadSQL --> Verify[独立证据 / 范围校验]
    Sandbox --> Verify
    Verify -->|私有汇总报告| Journal

    API --> MySQL[(MySQL)]
    Catalog --> MySQL
    API --> Redis[(Redis)]
    Gateway --> Redis
    Worker --> MySQL
```

普通咨询由现有确定性 LangGraph 工作流处理。命中复杂研究规则时，Chat 只执行安全扫描并显示结构化请求入口，不在该轮运行 SQL/RAG、模型或付费 Judge；提交请求仍不会启动模型。请求需独立运营人员审批，随后由既有 Worker 调用 Deep Agents，并在发布报告前执行独立验证。原生只读 Harness 与 Coding Sandbox 基准是回归/评测资产，不是第二个默认聊天引擎。

## 业务流程

**普通咨询**

```mermaid
sequenceDiagram
    participant U as 用户 / Vue
    participant G as Java Gateway
    participant A as FastAPI
    participant L as LangGraph
    participant D as SQL / RAG
    participant V as 来源与质量校验
    U->>G: 提交咨询
    G->>A: 转发 Chat SSE
    A->>A: 安全扫描与意图识别
    A->>L: 普通咨询准备
    L->>D: 结构化查询 / 知识检索
    D-->>V: 事实、来源或明确缺证据状态
    V->>A: 校验候选答复并持久化
    A-->>U: SSE 返回已持久化答复
```

**复杂研究**

```mermaid
sequenceDiagram
    participant U as 用户 / Vue
    participant A as FastAPI
    participant J as 私有 Journal
    participant O as 独立运营管理员
    participant W as Worker
    participant H as Deep Agents
    participant S as 只读 SQL / 按需 Sandbox
    participant V as 独立校验
    U->>A: 复杂研究意图
    A-->>U: 结构化表单入口（不执行模型）
    U->>A: 指定院校、专业和数据范围
    A->>J: 会话归属请求，状态 PENDING_APPROVAL
    O->>J: 审批不可变请求摘要
    W->>J: 领取已审批任务
    W->>H: 受控研究调用
    H->>S: 有界、授权的数据查询 / 分析
    S-->>V: 工具回执与证据
    V->>J: 仅记录已校验的终态和汇总
    U->>A: 查询状态 / SSE / 私有报告
    A-->>U: 返回会话所有者可见结果
```

当前研究 Chat 接入默认为关闭，且 production/industrial profile 不开放；标准演示环境也不会执行真实模型研究。该流程的合成 HTTP/审批/Worker/隔离测试见 [`tests/test_chat_research_runs.py`](tests/test_chat_research_runs.py)。

## 快速开始

### 1. 无模型密钥的本地全栈演示（推荐）

需要 Python 3.10 或 3.11、Docker Engine 与 Docker Compose v2.24+。该方式启动 Java Gateway/Catalog、FastAPI、Vue 静态前端、MySQL、Redis 与质检 Worker；使用合成数据，不需要 API Key。

```bash
git clone https://github.com/Xander-Xai/Gaobao-Advisor.git
cd Gaobao-Advisor
python -m pip install -e .
python scripts/setup_full_env.py
python scripts/compose_standard.py --project-name gaobao-demo up --build -d
```

`setup_full_env.py` 会生成权限为 `0600` 的 `.env.full`，并只显示一次本地管理员密码；请自行保存，不要提交该文件。访问：

| 服务 | 地址 |
|---|---|
| Web 应用 | <http://localhost>（默认；可用 `GAOBAO_HTTP_PORT` 改端口）|
| 数据浏览器 | <http://localhost/data> |
| 运营工作台 | <http://localhost/admin> |
| 健康状态 | <http://localhost/api/v1/health> |
| FastAPI OpenAPI | <http://localhost/docs>（仅 Python FastAPI 路由）|

验证合成数据与 RAG：

```bash
curl -fsS http://localhost/api/v1/health
curl -fsS 'http://localhost/api/v1/data/overview'
curl -fsS -X POST http://localhost/api/v1/knowledge/search \
  -H 'Content-Type: application/json' \
  -d '{"query":"平行志愿的投档规则是什么"}'
```

健康状态应标记 `SYNTHETIC_DEMO`。无模型密钥时，普通咨询使用确定性模板并显式标记降级。

上述无 Key 全栈命令、Vue → Gateway → Java Catalog → MySQL 的筛选/跨页/数据来源核对、普通 Chat 的引用与拒答结果，以及 Java 招生查询的参数、索引与只读边界，见[干净环境复现证据](docs/validation/demo-closeout-20261202.md)。Java Catalog 的 `/api/v1/catalog/**` 不在 FastAPI 生成的 OpenAPI 中；其契约与验证见 [Java 微服务文档](docs/java-microservices.md#招生历史查询接口2026-12-02)。

```bash
curl -N -X POST http://localhost/api/v1/chat \
  -H 'Content-Type: application/json' \
  -d '{"session_id":"demo-session-001","scene":"gaokao","message":"我是示例省·甲的物理类考生，600分，想了解计算机专业（合成演示）"}'
```

首次请求会忽略请求体里的会话 ID，返回服务端签发的 ID 和 Bearer token；该咨询输出只演示软件行为，不是志愿建议。复杂研究短语会被安全路由：默认环境明确拒绝启动研究；在获批、显式启用的非生产环境才显示结构化表单，仍需独立运营审批。停止服务并保留本地数据卷：

```bash
python scripts/compose_standard.py --project-name gaobao-demo down
```

Compose 项目名用于隔离容器与命名卷；端口 80 若已占用，可在启动时设置
`GAOBAO_HTTP_PORT=18080 python scripts/compose_standard.py --project-name gaobao-demo up --build -d`，
访问 `http://localhost:18080`。非 Java 演示拓扑的前端直连端口可通过
`GAOBAO_FRONTEND_PORT` 调整。`down` 默认保留数据库卷；
只有明确要删除本项目演示数据时，才使用 `down --volumes`。升级时使用相同项目名
重新执行 `up --build -d`；本地回滚步骤见[故障排除指南](docs/FAQ-TROUBLESHOOTING.md#9-紧急回滚)。

### 2. 可选真实模型开发模式

本地运行需要 Python 3.10/3.11、Node.js 20；以下示例使用 SQLite 合成库与普通咨询链路。配置的模型服务会产生外部请求和费用；只使用你有权使用的凭据，并设置提供商可用的预算/限额。

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
python -m scripts.seed_demo_data --db data/demo.db --reset
export DATABASE_URL=sqlite:///data/demo.db
export LLM_API_KEY='由你本地提供'
export LLM_BASE_URL='https://api.example.com/v1'
export LLM_MODEL='your-model-id'
uvicorn server.main:app --reload
```

MiniMax（OpenAI 兼容，按量付费）研究预设：`RESEARCH_LLM_PROVIDER=minimax-m3`（`MiniMax-M3`）或
`RESEARCH_LLM_PROVIDER=minimax-m3-flash`（`MiniMax-M3.1-Flash`），国内站 `https://api.minimax.cn/v1`，
国际站 `https://api.minimax.io/v1`，以 Key 所属平台为准、不要混用。复杂研究链路使用独立变量
（`RESEARCH_LLM_PROVIDER/RESEARCH_LLM_API_KEY/RESEARCH_LLM_BASE_URL/RESEARCH_LLM_MODEL`、
`RESEARCH_LLM_MAX_OUTPUT_TOKENS`、`RESEARCH_LLM_REASONING_EFFORT`），不会覆盖普通 Chat/Judge 的
`LLM_*` 或全局 `OPENAI_*` 配置；建议单次请求超时 `GAOBAO_PROVIDER_TIMEOUT_SECONDS=120`。

研究链路默认使用 `minimax-m3-flash`（`MiniMax-M3.1-Flash`，国内端点），需要单独设置
`MINIMAX_API_KEY`；国际站须同时选择与该 Key 匹配的 `MINIMAX_BASE_URL`。旧部署若使用
OpenAI 兼容服务，必须显式设置 `RESEARCH_LLM_PROVIDER=openai` 和相应的 `OPENAI_API_KEY`、
`OPENAI_BASE_URL`（或 `OPENAI_API_BASE`）。独立研究服务必须同时设置
`RESEARCH_LLM_PROVIDER`、`RESEARCH_LLM_API_KEY`、`RESEARCH_LLM_BASE_URL` 和 `RESEARCH_LLM_MODEL`；
完整设置时不依赖 YAML 预设，也不会借用其他变量的密钥或地址。创建任务时可以暂不提供密钥，
但自定义 provider、base URL 和 model 仍需完整配置；执行前必须提供对应密钥。
模型 ID 必须与研究模型配置一致；历史 `openai:` 前缀仅表示兼容接口格式。
新建受管研究任务由服务端在审批 spec 中冻结版本化 provider、端点主机与端口以及规范化端点的 SHA-256 指纹，
不存储密钥或完整端点；审批者应核对主机、端口和指纹。claim 前检查身份，实际调用使用同一份配置快照，
且不跟随重定向。端点不可包含用户名、密码、查询参数、片段或多个尾随斜杠。
旧版未绑定 provider/端点的审批会在 claim 前被拒绝并保持原状态；需重新创建任务并重新审批。
普通 Chat 保留修复前的 YAML 解析及配置优先级；随仓库提供的配置在未显式覆盖时沿用原有 DeepSeek 地址与模型，
四空格缩进的自定义 YAML 则继续按原规则生效。切换服务时应核对地址、模型和对应的 `LLM_API_KEY`。
v3.1.5 的独立 Python 3.11 研究 Worker 镜像、锁文件、Host 收尾和 2026-12-03 合成真实模型验收证据见
[`docs/validation/minimax-final-acceptance-20261203.md`](docs/validation/minimax-final-acceptance-20261203.md)。

前端另开终端运行 `cd frontend && npm ci && npm run dev`，默认地址 <http://localhost:3080>。删除或停止模型配置后即可回到无 Key 的确定性路径。`LLM_API_KEY` 不要写入 shell 历史、截图、日志或仓库。
停止 API 和前端开发服务器分别按 Ctrl+C。

### 3. 全栈与工业部署候选

标准全栈本地 Compose 命令见上方。使用授权真实招生数据的部署是**候选合同**，不是生产许可；须先满足数据来源、隐私、TLS、凭据、备份恢复、可用性与实际业务验收门禁。环境文件、外部 MySQL/Redis、独立迁移、manifest pin 和 Java Catalog 凭据要求见[`工业部署与发布门禁`](docs/architecture/industrial-release-contract.md)。在该文档列出的外部资源与授权均已准备后，运行：

```bash
docker compose --env-file .env.industrial -f docker-compose.industrial.yml config --quiet
docker compose --env-file .env.industrial -f docker-compose.industrial.yml up --build -d
curl -fsS http://127.0.0.1:8088/api/v1/health/ready
docker compose --env-file .env.industrial -f docker-compose.industrial.yml down
```

这些命令仅用于候选配置验证，不是本轮执行过的生产部署，也不构成开放公网许可。

### 4. 可复现研究 Demo 与限制

项目提供普通咨询 API 的无 Key 演示。复杂研究路径在默认配置下关闭；没有授权数据、独立审批配置及真实模型授权时，正确结果是请求不可用或停止执行，不会用合成院校伪造招生研究。可在无外部模型调用的前提下复现会话隔离、幂等、审批状态、Worker 回执和私有报告契约：

```bash
# 先按开发模式安装 `.[dev]` 测试依赖
python -m pytest tests/test_chat_research_runs.py -q --no-cov --override-ini addopts=''
```

该测试用隔离数据库和注入的确定性 Worker 回执覆盖从 Chat 请求、独立审批到校验报告及跨会话拒绝；它**不是**真实 Deep Agents 模型表现、真实招生数据质量或生产 UAT 证据。已有真实回执（审批 → Worker → 私有报告）的复用说明见[复现证据](docs/validation/demo-closeout-20261202.md#approval--worker--private-report-reused-receipts-not-re-run)。仓库没有伪造 UI 截图；现有合成演示界面图见 [`docs/images`](docs/images/)。

## 工程能力与验证边界

状态含义并不互相替代：`IMPLEMENTED` 是代码存在，`INTEGRATED` 是接入正式业务调用链，`VERIFIED` 是指定测试范围通过，`MERGED` 是在默认分支，`PRODUCTION_VALIDATED` 仅表示真实生产验收。未测指标标为 `NOT_MEASURED`。

| 能力 | 实现 / 集成 | 已验证范围 | 未验证边界 |
|---|---|---|---|
| 普通咨询与来源治理 | IMPLEMENTED / INTEGRATED / MERGED | 合成 SQL/RAG、证据与拒答回归 | 真实招生结论与用户效果 `NOT_MEASURED` |
| Chat 复杂研究入口 | IMPLEMENTED / INTEGRATED / MERGED | 会话归属、请求幂等、审批、Worker、私有报告的合成 HTTP 测试 | 真实数据/模型/生产 UAT 尚未完成 |
| Deep Agents Harness | IMPLEMENTED / INTEGRATED / VERIFIED（MiniMax 真实调用） | 显式授权研究 Worker、受限工具和报告校验；MiniMax-M3.1-Flash 3/3 代表性研究任务经独立 SQL 回执与沙箱校验，真实 Token/延迟见 [`docs/validation/minimax-real-acceptance-20261201.md`](docs/validation/minimax-real-acceptance-20261201.md) | 更大规模成功率/稳定性、独立账单对账与生产 UAT 未完成 |
| Context / Session Snapshot | IMPLEMENTED / INTEGRATED | 标准本地合成全栈快照与隐私负例 | 用户真实记忆收益、生产隐私验收未完成 |
| Skills 与长期偏好记忆 | IMPLEMENTED；记忆为 opt-in 实验 | 合成与隔离测试 | 真实用户偏好安全与效果未测 |
| Sandbox | IMPLEMENTED / INTEGRATED（研究分析范围） | CI Docker 安全负例与合成描述性分析 | 多租户生产隔离未验证 |
| Agent Eval / 优化门禁 | IMPLEMENTED；合成 Eval 已集成 CI | 确定性/脚本化 Oracle、预算和回执完整性 | 真实模型配对实验、独立人工 Gold 未完成 |
| Java / FastAPI / Vue 全栈 | IMPLEMENTED / INTEGRATED / MERGED | 主线 CI 含 Python、Vue、MySQL、Redis、Compose smoke；Java 招生历史查询在真实 MySQL 8.4 + Redis + Gateway 本地联调通过，`EXPLAIN` 命中覆盖索引 | 真实业务部署、容量/SLO 未验证 |

唯一动态状态入口为 [`docs/PROJECT_STATUS.md`](docs/PROJECT_STATUS.md)，其中记录当前边界、证据链接及实时 GitHub 查询方式。当前分支、Issue、PR、CI、Release 等可能变化的信息请以 GitHub 为准。

2026-12-02 最终治理记录：在冻结的咨询/RAG/Judge 代码路径上，真实硅基流动 `Qwen/Qwen3-8B` 对 39 条 owner-attested 业务用例完成 **39/39** 的确定性内容/引用检查，0 个 critical failure；SQL 15/15、拒答 10/10、多轮 4/4、政策 RAG 10/10；development 26/26、holdout 13/13。该数字不是模型准确率或真实招生正确率；holdout 中的 `GAOBAO-REAL-RAG-018` 已参与政策兜底定向修复，因此 holdout 不再构成独立泛化测试。最终冻结轮在候选代码上完整重跑的延迟为 p50 33.4s、p95 50.0s、max 114.1s（v3.1.0 基线 p50 34.3s、p95 63.1s、max 324.1s；单次观测，不是 SLA）。政策答案在模型草稿为空或被确定性门拒绝时，改为引用检索语料的抽取式回答；新增“答案需与检索证据共享 4-gram”和“不得把合成示例院校当作真实例子”两条确定性门。`JUDGE_UNAVAILABLE` 的真实根因是 Qwen3 隐藏思考耗尽 8s 诊断预算；v3.1.2 对结构化 Judge 调用关闭思考，并用 3 条代表性真实用例验证（2.8–5.4s，全部维度评分）；最终冻结轮已在候选代码上完整重跑 39 条并保留可复核回执。普通咨询、Judge 与 Deep Agents 的 Provider 用量、缓存命中、调用次数和耗时已接入现有 Prometheus 指标；费用仅为可选本地估算，供应商账单仍未对账。完整边界见 [`docs/validation/real-model-eval-20261202.md`](docs/validation/real-model-eval-20261202.md)。

2026-12-01 真实研究验收：MiniMax-M3.1-Flash 的 3 个代表性研究范围达到 `VERIFIED_PARTIAL_RESEARCH`，包含独立 SQL 回执与沙箱校验；首次/重试失败尝试保留在证据中，不能表述为无失败的完整成功率。真实研究成本为按量付费快照估算（≈¥0.365），不等于实际账单对账。Provider 账单、Context 真实收益、真实招生质量与生产 UAT 仍为 `NOT_MEASURED`；详见 [`docs/validation/minimax-real-acceptance-20261201.md`](docs/validation/minimax-real-acceptance-20261201.md)。

## 技术栈

| 职责 | 实际使用 |
|---|---|
| 前端 | Vue 3、Vite、Pinia、Vue Router、TypeScript（运营界面） |
| API 与业务编排 | FastAPI、Pydantic、SSE；LangGraph 确定性咨询图 |
| 复杂研究 Harness | 可选 Deep Agents SDK，由独立、审批后 Worker 调用 |
| Context 与 Skills | 受限会话上下文/加密快照；显式 Skills；可选、默认关闭的独立偏好记忆 |
| 数据与检索 | MySQL 8.4、SQLAlchemy、Alembic、Redis、BM25；可选 Dense embedding |
| Sandbox | Docker 隔离分析执行，固定输入与独立结果校验；不是通用 Shell Agent |
| Eval | Python 合成业务集、独立 SQL/证据 Oracle、配对评测输入契约 |
| 基础设施与观测 | Java 21/Spring Gateway 与只读 Catalog、Docker Compose、Nginx、Prometheus、可选 Sentry |
| 质量与安全 | pytest、Vitest、Ruff、CodeQL、gitleaks、pip-audit、npm audit |

## 文档导航

- [快速上手、文档地图与主要入口](docs/README.md)
- [当前项目状态与验收缺口](docs/PROJECT_STATUS.md)
- [系统架构、路由与模块职责](docs/architecture/README.md)
- [产品能力与架构边界](docs/architecture/product-capabilities-and-boundaries.md) · [模块责任与工程验收](docs/architecture/module-responsibilities-and-acceptance.md)
- [私有复杂研究 TaskRun](docs/admissions-research-taskrun.md) · [Chat 请求与报告](docs/admissions-research-private-report-20261125.md)
- [开发与贡献](CONTRIBUTING.md) · [测试 / Eval 手册](benchmarks/README.md)
- [数据库结构](docs/database-schema-matrix.md) · [FastAPI OpenAPI（不含 Java Catalog）](http://localhost/docs) · [Java Catalog 接口](docs/java-microservices.md#招生历史查询接口2026-12-02)
- [本地部署与工业候选门禁](docs/architecture/industrial-release-contract.md) · [Java 服务](docs/java-microservices.md)
- [安全政策](SECURITY.md) · [隐私边界](PRIVACY.md) · [数据许可](DATA_LICENSE.md)
- [版本变更](CHANGELOG.md) · [架构决策记录](docs/superpowers/adr/)

## 版本、许可与归属

应用版本由 [`server/__init__.py`](server/__init__.py) 定义（当前 `3.1.4`）；[`v3.1.4`](https://github.com/Xander-Xai/Gaobao-Advisor/releases/tag/v3.1.4) 是最终工程冻结版本，包含 Java Catalog 跨年位次对比、脚本收敛、39 条真实模型回归重跑与文档/Issue 事实修正，生产验收仍为 HOLD。`v3.1.3` 是针对 #204/#216/#219 的聚焦能力缺口补丁（研究沙箱契约与诊断、Retry-After 治理、记忆能力定向复核）。GitHub 发布 [`v3.1.0`](https://github.com/Xander-Xai/Gaobao-Advisor/releases/tag/v3.1.0) 仍是最初的工程收尾版本，源码目标为对应的默认分支提交。该版本仅分发源码与合成演示数据，不表示真实招生服务、业务效果验证或生产部署；生产验收仍为 HOLD。前端包版本 `0.0.0` 是私有构建配置，不代表发布版本；仓库另有一个归档用途的非语义化 Tag，不作为产品版本。代码采用 [MIT License](LICENSE)；演示数据与合成语料的授权见 [DATA_LICENSE.md](DATA_LICENSE.md)，第三方及上游代码归属见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。MIT 代码许可不授予再分发使用者导入的第三方招生数据或语料的权利。
