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
GAOBAO_ADMIN_PASSWORD='choose-a-strong-password' python scripts/setup_full_env.py
GAOBAO_HTTP_PORT=18080 python scripts/compose_standard.py --project-name gaobao-demo up --build -d
```

1. 打开 `http://localhost:18080/data`，在“招生历史查询”选择“示例省·甲 / 物理类”，年份留空，查询、加载更多并核对“来源”。
2. 打开 `http://localhost:18080/`，问“平行志愿的投档规则是什么？”，查看引用和无 Key 降级提示。

**职责**：Vue 展示，Gateway 路由，Java Catalog 只读查 MySQL，FastAPI/LangGraph 负责普通咨询与证据，独立审批后的研究由 Worker 完成。FastAPI OpenAPI **不含** Java Catalog。

[贡献指引](CONTRIBUTING.md) · [干净环境复现证据](docs/validation/demo-closeout-20261202.md) · [当前验收状态](docs/PROJECT_STATUS.md) · [Java Catalog 契约](docs/java-microservices.md)

## 你可以做什么

- 进行多轮志愿咨询，查询院校、专业、历史录取数据与招生计划。
- 在知识检索有依据时查看来源；缺证据、数据或检索资产异常时明确降级或拒答。
- 通过 Vue 数据浏览器（当前 UI 仅支持省份、年份、科类）查看演示数据；Java Catalog 只读接口额外支持分数/位次筛选（`/api/v1/catalog/screen`），但当前 Vue UI 未接入对应控件。通过运营工作台管理质检任务和审核。
- 在完成授权数据、模型、Sandbox 与审批策略配置的标准运行时中提交结构化复杂研究请求；请求属于会话所有者，低风险范围由服务端确定性策略自动授权，高风险仍需独立运营审批，完成后仅返回经过校验的汇总报告。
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

    API --> Route{请求分类 classify_request}
    Route -->|其余六类路径| Graph[LangGraph 咨询准备图]
    Route -->|DYNAMIC_RESEARCH| Gate{能力门 research_gate}
    Gate -->|不可用：显式原因| Unavailable[不生成进度或伪造结果]
    Gate -->|已配置| Form[结构化研究表单]
    Graph --> SQL[结构化 SQL 查询]
    Graph --> RAG[BM25 / 可选 Dense RAG]
    SQL --> Evidence[来源与质量校验]
    RAG --> Evidence
    Evidence --> Persist[持久化最终答复]
    Persist -->|SSE| Vue
    Form -->|会话 Bearer / 幂等请求| AuthPolicy[服务端自动授权策略]
    AuthPolicy -->|低风险 AUTO_AUTHORIZED| Journal[(私有 Research Journal)]
    AuthPolicy -->|高风险 PENDING_APPROVAL| Journal
    Operator[独立运营审批] -->|仅高风险| Journal
    Journal --> Supervisor[进程内 Supervisor Worker]
    Supervisor --> Worker[受控执行 execute_approved]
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

普通咨询由现有确定性 LangGraph 工作流处理。`classify_request` 给出七条互斥路径（SQL_FACT / POLICY_RAG / PERSONALIZED_GRAPH / DETERMINISTIC_STAT / DYNAMIC_RESEARCH / CLARIFY / REFUSE）；只有 `DYNAMIC_RESEARCH` 真正改变调度，`REFUSE` 抑制模型草稿，其余路径主要是可观测标签；`CLARIFY` 由 `profile_check` 的真实缺失槽位驱动——当结构化事实或个性化咨询缺少省份、分数/位次或科类时，图返回追问且本轮有效路径记为 `CLARIFY`，补齐信息后继续原任务；政策/知识问题不会因画像不全被强制追问。RAG 无证据时走 REFUSE，不会升级为研究。命中研究意图时，Chat 只执行安全扫描并显示结构化请求入口，不在该轮运行 SQL/RAG、模型或付费 Judge；提交请求仍不会启动模型。标准运行时在完成授权数据、模型、固定 Sandbox 镜像与审批策略配置后默认开放该能力：`research_gate()` 缺配置时返回显式原因而非伪造成果；`research_authorization.py` 对满足全部低风险条件的请求自动授权，并在同一事务写入审计，否则保留独立运营审批；进程内 Supervisor 只领取已批准任务，通过既有 `execute_approved` 路径执行，保留租约/隔离与超时契约。原生只读 Harness 与 Coding Sandbox 基准是回归/评测资产，不是第二个默认聊天引擎。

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
    participant C as 路由分类 / 能力门
    participant P as 服务端授权策略
    participant J as 私有 Journal
    participant O as 独立运营管理员
    participant W as 进程内 Supervisor
    participant H as Deep Agents
    participant S as 只读 SQL / 按需 Sandbox
    participant V as 独立校验
    U->>A: 自然语言请求
    A->>C: classify_request 七路径分类
    alt RAG 无证据
        C-->>U: REFUSE，不升级为研究
    else DYNAMIC_RESEARCH 且能力就绪
        C-->>U: 结构化表单入口（不执行模型）
        U->>A: 指定院校、专业和数据范围
        A->>P: evaluate_auto_authorization
        alt 低风险全部条件满足
            P->>J: APPROVED，审计 AUTO_AUTHORIZED / auto_policy:v1
        else 高风险或条件缺失
            P->>J: PENDING_APPROVAL，审计 HUMAN_APPROVAL_REQUIRED
            O->>J: 独立审批不可变请求摘要
        end
        W->>J: 领取已批准任务
        W->>H: 经 execute_approved 受控研究调用
        H->>S: 有界、授权的数据查询 / 分析
        S-->>V: 工具回执与证据
        V->>J: 仅记录已校验的终态和汇总
        U->>A: 查询状态 / SSE / 审计 / 私有报告
        A-->>U: 返回会话所有者可见结果
    else 能力未配置
        C-->>U: 列出缺失前置条件，不生成研究结果
    end
```

研究 Chat 接入在完成配置的标准运行时默认开启；生产环境仍未验收，industrial profile 启动时要求 `ADMISSIONS_RESEARCH_ENABLED=false` 并保持关闭，标准无 Key 演示也不执行真实模型研究。开关、前置条件与授权审计见[私有复杂研究 TaskRun](docs/admissions-research-taskrun.md)；确定性契约测试见 [`tests/test_research_default_governance.py`](tests/test_research_default_governance.py) 与 [`tests/test_chat_research_runs.py`](tests/test_chat_research_runs.py)。

## 快速开始

### 1. 无模型密钥的本地全栈演示（推荐）

需要 Python 3.10 或 3.11、Docker Engine 与 Docker Compose v2.24+。该方式启动 Java Gateway/Catalog、FastAPI、Vue 静态前端、MySQL、Redis 与质检 Worker；使用合成数据，不需要 API Key。

```bash
git clone https://github.com/Xander-Xai/Gaobao-Advisor.git
cd Gaobao-Advisor
python -m pip install -e .
GAOBAO_ADMIN_PASSWORD='choose-a-strong-password' python scripts/setup_full_env.py
python scripts/compose_standard.py --project-name gaobao-demo up --build -d
```

`setup_full_env.py` 会生成权限为 `0600` 的 `.env.full`；管理员密码由你通过 `GAOBAO_ADMIN_PASSWORD`（或 `--admin-password`）提供，脚本只写入 PBKDF2 哈希，明文不会写入磁盘、stdout 或 CI 日志。请妥善保管该密码，不要提交 `.env.full`。访问：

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

首次请求会忽略请求体里的会话 ID，返回服务端签发的 ID 和 Bearer token；该咨询输出只演示软件行为，不是志愿建议。复杂研究短语会被安全路由：缺少授权数据/模型/Sandbox/审批策略配置时明确给出缺失原因且不启动研究；完成配置的标准运行时显示结构化表单，低风险由服务端策略自动授权、高风险仍需独立运营审批。停止服务并保留本地数据卷：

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

项目提供普通咨询 API 的无 Key 演示。复杂研究能力在完成配置的标准运行时默认开放：主开关 `ADMISSIONS_RESEARCH_ENABLED` 与用户入口 `ADMISSIONS_RESEARCH_USER_REQUESTS_ENABLED` 默认 `true`，`ADMISSIONS_RESEARCH_EMERGENCY_STOP` 默认 `false`（紧急停止立即关闭新请求和执行），`ADMISSIONS_RESEARCH_AUTO_AUTHORIZE` 默认 `true`，`ADMISSIONS_RESEARCH_AUTO_DAILY_LIMIT` 默认 2（每会话 24 小时自动授权上限），`ADMISSIONS_RESEARCH_WORKER_ENABLED` 默认 `true`、`ADMISSIONS_RESEARCH_WORKER_BATCH` 默认 1（上限 3）。仍需显式配置 `ADMISSIONS_RESEARCH_DATASET_REF`、私有 0700 目录下的 `ADMISSIONS_RESEARCH_JOURNAL`、`ADMISSIONS_RESEARCH_MODEL_ID`、`ADMISSIONS_RESEARCH_IMAGE_ID`（sha256 固定摘要）与 `ADMISSIONS_RESEARCH_APPROVAL_REF`，并具备研究模型凭据。缺少任何一项时 Web 入口列出具体原因，不会伪造研究进度或结果；industrial profile 在启动时要求主开关为 `false`。

Web 入口位于 Chat 的结构化研究表单：前端优先请求专用 `GET /capability`，并回退到 `/options` 的 `capability` 字段与 SSE `research_intent.reasons` 展示就绪状态；提交后通过 `GET /{run_id}/authorization-audit` 查看授权决策。专用端点已验证可用；匿名请求只返回布尔状态，带会话凭据时返回明确的前置条件原因。低风险范围（授权数据集、固定镜像、批准模型/策略、会话所有者、两校且最多五个连续年份、出站抓取关闭、无提权标记）由服务端确定性策略自动授权，审计决策 `AUTO_AUTHORIZED`、审批者 `auto_policy:v1`；其余请求保持 `PENDING_APPROVAL`，由独立运营人员审批（maker-checker 不变）。LLM 不授予权限。进程内 Supervisor 只消费已批准任务，运营 CLI/调度器仍保留用于显式受控运行。

可在无外部模型调用的前提下复现路由分类、能力门、授权审计、会话隔离、幂等和私有报告契约：

```bash
# 先按开发模式安装 `.[dev]` 测试依赖
python -m pytest tests/test_research_default_governance.py tests/test_chat_research_runs.py -q --no-cov --override-ini addopts=''
```

这些测试用隔离数据库和确定性回执覆盖服务端策略与生命周期；它们**不是**真实 Deep Agents 模型表现、真实招生数据质量或生产 UAT 证据。本地工作树没有研究模型密钥、固定 Sandbox 镜像或授权真实招生数据，因此真实验收在此环境为 `BLOCKED`，不是通过。已有真实回执（审批 → Worker → 私有报告）的复用说明见[复现证据](docs/validation/demo-closeout-20261202.md#approval--worker--private-report-reused-receipts-not-re-run)。仓库没有伪造 UI 截图；现有合成演示界面图见 [`docs/images`](docs/images/)。

## 工程能力与验证边界

状态含义并不互相替代：`IMPLEMENTED` 是代码存在，`INTEGRATED` 是接入正式业务调用链，`VERIFIED` 是指定测试范围通过，`MERGED` 是在默认分支，`PRODUCTION_VALIDATED` 仅表示真实生产验收。未测指标标为 `NOT_MEASURED`。

| 能力 | 实现 / 集成 | 已验证范围 | 未验证边界 |
|---|---|---|---|
| 普通咨询与来源治理 | IMPLEMENTED / INTEGRATED / MERGED | 合成 SQL/RAG、证据与拒答回归 | 真实招生结论与用户效果 `NOT_MEASURED` |
| Chat 复杂研究入口 | IMPLEMENTED / INTEGRATED / MERGED（PR #250） | 路由七路径、能力门、自动授权审计、会话归属、幂等、Supervisor、私有报告的确定性契约测试 | 真实数据/生产 UAT 未完成；本环境已验证研究入口表单与授权契约，但未重跑受控 Sandbox 执行 |
| Seven-path 路由与 Prompt | IMPLEMENTED / INTEGRATED / VERIFIED | 每轮记录有效路径（state/trace/指标/SSE）；仅 `DYNAMIC_RESEARCH` 改变调度，其余为可观测标签；版本化 `system_prompt.md` 实际加载 | 七路径不是七套独立工作流；缺少真实用户分布下的路由标注准确率 |
| LLM 资源治理 | IMPLEMENTED / INTEGRATED / VERIFIED（本地测试配额） | Redis Lua 共享 RPM/TPM/并发 + TTL 租约 + 任务预算；chat/judge/Deep Agents 接入；两进程共享配额 5 准入/15 拒绝/0 违规 | 真实供应商配额契约、真实 429、部署 Redis 故障演练与账单对账 `NOT_MEASURED` |
| 语义长期记忆 | IMPLEMENTED，默认 OFF | 共享偏好库身份、显式写入、筛查、去重/TTL/删除、Embedding 检索、受限注入 | 真实身份绑定/保留策略外部；真实 MiniMax A/B/C 无稳定增益且 +37% 输入 token，故不默认启用 |
| Deep Agents Harness | IMPLEMENTED / INTEGRATED / VERIFIED（MiniMax 真实调用） | 显式授权研究 Worker、受限工具和报告校验；MiniMax-M3.1-Flash 3/3 代表性研究任务经独立 SQL 回执与沙箱校验，真实 Token/延迟见 [`docs/validation/minimax-real-acceptance-20261201.md`](docs/validation/minimax-real-acceptance-20261201.md) | 更大规模成功率/稳定性、独立账单对账与生产 UAT 未完成 |
| Context / Session Snapshot | IMPLEMENTED / INTEGRATED | 标准本地合成全栈快照与隐私负例 | 用户真实记忆收益、生产隐私验收未完成 |
| Skills 与长期偏好记忆 | IMPLEMENTED；结构化偏好 opt-in，语义记忆默认 OFF | 合成与隔离测试；上下文/技能历史 A/B 负向结果保留 | 真实用户偏好安全与效果未测 |
| Sandbox | IMPLEMENTED / INTEGRATED（研究分析范围） | CI Docker 安全负例与合成描述性分析 | 多租户生产隔离未验证 |
| Agent Eval / 优化门禁 | IMPLEMENTED；合成 Eval 已集成 CI | 确定性/脚本化 Oracle、预算和回执完整性；真实 `/api/v1/chat` MiniMax 验收 13/13、Provider 故障降级 13/13；新增 22 条困难集与真实模型 Evidence Gate A/B/C（同一候选三变体） | 独立第三方人工盲审、更大样本与生产 UAT 未完成 |
| Java / FastAPI / Vue 全栈 | IMPLEMENTED / INTEGRATED / MERGED | 主线 CI 含 Python、Vue、MySQL、Redis、Compose smoke；Java 招生历史与多条件筛选 `/catalog/screen` 在真实 MySQL 8.4 本地联调通过（`total=3048`，provenance 1.1.0） | 真实业务部署、容量/SLO 未验证；只读单机，非 Java 平台宣称 |

唯一动态状态入口为 [`docs/PROJECT_STATUS.md`](docs/PROJECT_STATUS.md)，其中记录当前边界、证据链接及实时 GitHub 查询方式。当前分支、Issue、PR、CI、Release 等可能变化的信息请以 GitHub 为准。

2026-12-07 最终定标（PR #258，干净 SHA `d0528b8`，`git_dirty=false`）：**困难集默认产品配置 22/22**（12 条确定性路径、6 条模型路径、6/6 首次通过、0 降级、30 calls、93.9s）；**模型路径消融 22/22、首次通过 16/18**（2 条降级但完成、90 calls、298.9s；早前复跑 21/22、13–15/18，保留运行间波动）。**Evidence Gate A/B/C**：最终干净轮 18/18 三臂均正确、0 泄漏、0 误杀（`evidence_gate_abc_20261206T185029Z.json`，干净 `d0528b8`）；带真实错误结论的预最终轮 A 16/18（1 条错误结论泄漏），B/C 0 泄漏，错误放行 0/1、误杀 0/16、回退挽救 1/1，坏例为 `ADV-POL-16`“引用正确但顺序不重要”（**该预最终轮为历史 dirty tree 实验：base `9941b73`、tree `8c406c6`、`git_dirty=true`，不属于干净 `d0528b8` 定标**）。**DYN-05 根因已纠正**：2026-12-06 的失败是 `OpenAIConnectionError` 未被重试，不是稀疏数据；修复后干净轮 6/6（3 完整、2 部分、1 预期拒答、0 失败、36 calls、141.8s、5 次 Sandbox）。**Workflow vs Agent（口径分列，不可混用）**：配对轮（2026-12-06）单任务平均为固定 Workflow 6/6、0 calls、0.0159s/task，动态 Agent 29.36s/task、30 calls；2026-12-07 干净复跑为 6 范围整组 141.8s、36 calls、164k tokens（≈23.6s/task 平均）。0.0159s 是单任务均值、141.8s 是整组总耗时，二者不得直接相减或对比。在受控结构化范围内动态 Agent 无准确率/契约收益，价值在沙箱执行与覆盖/失败契约。离线 Gate 探针 29 条，0 误杀/0 误放。完整核对见 [`docs/evaluation/final-hard-case-20261207.md`](docs/evaluation/final-hard-case-20261207.md)。

2026-12-07 简历候选指标（整组、同一冻结 22 用例集）：困难集严格通过 **12/22=54.5% → 22/22=100%**；模型调用 **90 → 30（-66.7%，模型路径消融 → 默认产品配置）**；整组评测耗时 **298.9s → 93.9s（-68.6%）**。限制：仅合成数据、冻结回归/困难集（`independence=false`，非独立盲测/非 holdout）、单轮观察且模型存在运行间波动；不代表生产招生准确率。

（历史轮次，保留根因发现；其“4 完整 + 2 稀疏 + 1 无数据”计数与 DYN-05 因果表述已由 2026-12-07 轮纠正）2026-12-06 补缺轮（PR #258，候选 SHA `df2d5f6`）：**评测器修正**——路由改为显式允许集合（`REFUSE`/空路由不再算对），边界不再用 `any(dims)`，重复/缺失/异常 case 显式处理（不静默缩小分母），`11/12` 更名为“已交付模型路径通过率”并新增可证明的 `rewrite_attempts==0` 严格首次通过率；Research 调用归因改为每个 `end/error` 只归属一个任务，重叠窗口显式暴露、不重复计数。**困难集**：22 条（6 结构化事实陷阱、4 政策结论陷阱、4 多轮、2 正控、6 对抗）冻结于 `benchmarks/b_lite_20261206/datasets/chat_hard_cases_20261206.json`，Gold 由合成数据按规则重算，AI 辅助客观核验、业主授权（`independence=false`，非独立盲审）。**Evidence Gate A/B/C**（同一批真实模型候选，B/C 不增加模型调用）：A 原始草稿 16/17 事实正确、1 条错误事实泄漏；B 门禁 0 泄漏；C 门禁+确定性回退 0 泄漏、17/17 正确；错误放行 0/1、正确误杀 0/16、回退挽救 1/1；多次复跑结论一致；最终在干净 SHA `0f335f8`（`git_dirty=false`）定标复跑。修复前负结果 `hardgate2`（错误放行 1.0）保留。**动态研究对照**：6 个新范围（4 完整、2 稀疏年份、1 无数据）经真实 Deep Agents + Sandbox + 宿主 Oracle，固定 Workflow 契约 6/6，Deep Agents 5/6（一次 2021–2025 稀疏范围 `DYN-05` 以 `unverified_research` 失败）、事实哈希 4/4；A 为 0 调用/0.0159s（单任务均值），B 为 30 调用/135,549 tokens/29.36s（单任务均值；复跑 B 6/6、35 调用/162,250 tokens/31.35s）——**在受控结构化研究范围内动态 Agent 无准确率/契约收益且存在运行间不稳定**，其价值限定为沙箱执行与覆盖/失败契约处理，需收缩表述。详见 [`docs/evaluation/hard-case-and-dynamic-20261206.md`](docs/evaluation/hard-case-and-dynamic-20261206.md)。

2026-12-06 v3.3.0 治理轮（PR #255 已合并，master `7f0c0a2`，基线 `8e91f74`）：正式 Chat 的 `CLARIFY` 由真实缺失槽位驱动；修复证据门对数据库已绑定数字/实体及“...专业”通用措辞的误杀；新增 Java 招生**导入→质检→审核→事务发布**写闭环（读写数据源分离、最小权限 writer、幂等键+规范哈希、乐观并发、服务端 token→角色鉴权、审计；**77 个 JVM 单元测试（catalog 69 + gateway 8）+ 16 个真实 MySQL 集成用例**，IT 已接入 CI 的 `java-mysql-integration` 任务）；完整结构化查询优先确定性路径（9/32，0 模型调用）；真实 MiniMax Chat 严格评测 N=32：32/32 系统交付、**模型首次通过 11/12（仅计进入模型路径的任务，不是 /32 准确率）**、9 确定性路径、1/32 降级；12 条正式合成 Research Eval：10 完整、1 部分、1 合理拒答、0 系统失败，11 次真实 Sandbox；Workflow 与 Deep Agents 对照事实 11/11 一致、契约 12/12。合成数据 + 业主审核 Gold（**非**独立盲测、**非**模型准确率、**非**生产验证）。边界见 [`docs/evaluation/final-acceptance-20261206.md`](docs/evaluation/final-acceptance-20261206.md)。

2026-12-05 v3.2.1 补丁：研究 Worker 镜像已在锁文件中固定 `redis==8.1.0` 并通过构建期导入检查，与 API 使用同一 `REDIS_URL` 和 `gaobao:llm:v1:<provider>` 配额命名空间；Redis 必需或 `fail_closed` 时启动/运行不可用不会再静默退回 LocalBackend，开发环境 `local_fallback` 仍可用且可观测。低配额两进程验证为 5 准入 / 15 拒绝 / 0 违规且租约释放；一次正式入口真实 MiniMax + Deep Agents + Sandbox 研究任务在 `RedisBackend` 上达到 `VERIFIED_RESEARCH`，8 次真实模型调用全部按 Redis 配额准入并完成 usage 结算。v3.2.0 的复杂研究证据是历史 LocalBackend 结果，两者不合并计算。详见 [`docs/validation/harness-e2e-20261205.md`](docs/validation/harness-e2e-20261205.md)。

2026-12-05 B+ 治理轮（v3.2.0）实测：完整 Python 回归 **2152 passed / 48 skipped / 3 xfailed**；真实 MiniMax-M3.1-Flash 经正式 `/api/v1/chat` 入口完成 **13/13** 业务结果（路由、研究表单、拒答、安全拦截、跨会话隔离），不可达 Provider 场景 **13/13** 确定性降级且失败保留；共享 LLM Governor 两进程共享测试配额 **5 准入 / 15 拒绝 / 0 配额违规**；Java `catalog` 测试 **27/27**，真实 MySQL `screen` 返回 `total=3048` 与数据快照 provenance；语义记忆真实 A/B/C **无稳定增益且输入 token +37%**，因此保持默认关闭。这些均为合成数据/本地工程验证，不是生产 SLA、真实招生准确率或供应商账单。

2026-12-02 最终治理记录：在冻结的咨询/RAG/Judge 代码路径上，真实硅基流动 `Qwen/Qwen3-8B` 对 39 条 owner-attested 业务用例完成 **39/39** 的确定性内容/引用检查，0 个 critical failure；SQL 15/15、拒答 10/10、多轮 4/4、政策 RAG 10/10；development 26/26、holdout 13/13。该数字不是模型准确率或真实招生正确率；holdout 中的 `GAOBAO-REAL-RAG-018` 已参与政策兜底定向修复，因此 holdout 不再构成独立泛化测试。最终冻结轮在候选代码上完整重跑的延迟为 p50 33.4s、p95 50.0s、max 114.1s（v3.1.0 基线 p50 34.3s、p95 63.1s、max 324.1s；单次观测，不是 SLA）。政策答案在模型草稿为空或被确定性门拒绝时，改为引用检索语料的抽取式回答；新增“答案需与检索证据共享 4-gram”和“不得把合成示例院校当作真实例子”两条确定性门。`JUDGE_UNAVAILABLE` 的真实根因是 Qwen3 隐藏思考耗尽 8s 诊断预算；v3.1.2 对结构化 Judge 调用关闭思考，并用 3 条代表性真实用例验证（2.8–5.4s，全部维度评分）；最终冻结轮已在候选代码上完整重跑 39 条并保留可复核回执。普通咨询、Judge 与 Deep Agents 的 Provider 用量、缓存命中、调用次数和耗时已接入现有 Prometheus 指标；费用仅为可选本地估算，供应商账单仍未对账。完整边界见 [`docs/validation/real-model-eval-20261202.md`](docs/validation/real-model-eval-20261202.md)。

2026-12-01 真实研究验收：MiniMax-M3.1-Flash 的 3 个代表性研究范围达到 `VERIFIED_PARTIAL_RESEARCH`，包含独立 SQL 回执与沙箱校验；首次/重试失败尝试保留在证据中，不能表述为无失败的完整成功率。真实研究成本为按量付费快照估算（≈¥0.365），不等于实际账单对账。Provider 账单、Context 真实收益、真实招生质量与生产 UAT 仍为 `NOT_MEASURED`；详见 [`docs/validation/minimax-real-acceptance-20261201.md`](docs/validation/minimax-real-acceptance-20261201.md)。

## 技术栈

| 职责 | 实际使用 |
|---|---|
| 前端 | Vue 3、Vite、Pinia、Vue Router、TypeScript（运营界面） |
| API 与业务编排 | FastAPI、Pydantic、SSE；LangGraph 确定性咨询图 |
| 复杂研究 Harness | 配置完成后默认可用的 Deep Agents SDK，由已批准任务对应的 Worker / 进程内 Supervisor 调用 |
| 模型资源治理 | Redis Lua 共享 RPM/TPM/并发、TTL 租约、任务级调用/Token 预算；本地降级或 fail-closed |
| 长期记忆 | 结构化偏好库（opt-in）+ 语义记忆表（默认关闭，可检索/删除，不作为招生证据） |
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
- [开发与贡献](CONTRIBUTING.md) · [测试 / Eval 手册](benchmarks/README.md) · [评测索引（唯一入口）](docs/evaluation/INDEX.md)
- [数据库结构](docs/database-schema-matrix.md) · [FastAPI OpenAPI（不含 Java Catalog）](http://localhost/docs) · [Java Catalog 接口](docs/java-microservices.md#招生历史查询接口2026-12-02)
- [本地部署与工业候选门禁](docs/architecture/industrial-release-contract.md) · [Java 服务](docs/java-microservices.md)
- [安全政策](SECURITY.md) · [隐私边界](PRIVACY.md) · [数据许可](DATA_LICENSE.md)
- [版本变更](CHANGELOG.md) · [架构决策记录](docs/superpowers/adr/)

## 版本、许可与归属

应用版本由 [`server/__init__.py`](server/__init__.py) 定义（当前 `3.3.0`）。PR #258 是 v3.3.0 之上的评测与缺陷修复候选（最终代码 SHA `d0528b8`，不改变发布版本号）；生产验收仍为 **HOLD**。[`v3.3.0`](https://github.com/Xander-Xai/Gaobao-Advisor/releases/tag/v3.3.0) 是 B-Lite + Java 收尾轮，[`v3.2.2`](https://github.com/Xander-Xai/Gaobao-Advisor/releases/tag/v3.2.2) 修复质检 Worker 空闲假故障（Redis `socket_timeout` 必须大于 `BRPOP` 阻塞窗口）、CodeQL #30 明文密码输出，以及研究评测的 Governor 指标聚合；不改变 Agent/Java/RAG/Memory 的功能边界。[`v3.2.1`](https://github.com/Xander-Xai/Gaobao-Advisor/releases/tag/v3.2.1) 收尾共享 Redis governor，[`v3.2.0`](https://github.com/Xander-Xai/Gaobao-Advisor/releases/tag/v3.2.0) 加入研究默认开启、语义记忆（默认关闭）、Java `/screen` 与版本化 `system_prompt.md`；[`v3.1.4`](https://github.com/Xander-Xai/Gaobao-Advisor/releases/tag/v3.1.4) 是 39 条真实模型回归重跑时的版本。所有版本均为合成数据/本地工程验证，生产验收仍为 HOLD。前端包版本 `0.0.0` 是私有构建配置，不代表发布版本；仓库另有一个归档用途的非语义化 Tag，不作为产品版本。代码采用 [MIT License](LICENSE)；演示数据与合成语料的授权见 [DATA_LICENSE.md](DATA_LICENSE.md)，第三方及上游代码归属见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。MIT 代码许可不授予再分发使用者导入的第三方招生数据或语料的权利。
