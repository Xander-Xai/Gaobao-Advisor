# Gaobao Advisor｜高考志愿智能顾问

[![CI](https://github.com/Xander-Xai/Gaobao-Advisor/actions/workflows/ci.yml/badge.svg?branch=master)](https://github.com/Xander-Xai/Gaobao-Advisor/actions/workflows/ci.yml)
[![CodeQL](https://github.com/Xander-Xai/Gaobao-Advisor/actions/workflows/codeql.yml/badge.svg?branch=master)](https://github.com/Xander-Xai/Gaobao-Advisor/actions/workflows/codeql.yml)
[![MIT License](https://img.shields.io/badge/code-MIT-blue.svg)](LICENSE)
[![Python 3.10–3.11](https://img.shields.io/badge/Python-3.10%E2%80%933.11-blue.svg)](pyproject.toml)
[![Vue 3](https://img.shields.io/badge/Frontend-Vue%203-42b883.svg)](frontend/package.json)

## 1. 项目定位与业务背景

Gaobao Advisor（高报）是一个面向中国高考志愿咨询场景的全栈开源示例。它把**结构化招生数据**、**可追溯证据**、**受约束的咨询工作流**与**人工审批后的复杂研究**连接起来：Agent 负责多轮上下文与受控研究，录取事实始终以经过来源登记与校验的数据为准。

仓库随附的招生数据与知识语料均为**合成演示内容**，**不能用于真实志愿决策**。生产验收状态为 **HOLD**。当前边界见 [`docs/PROJECT_STATUS.md`](docs/PROJECT_STATUS.md)，评测口径与原始证据见 [`docs/evaluation/INDEX.md`](docs/evaluation/INDEX.md)。

## 2. 关键业务能力及使用场景

- **多轮志愿咨询**：查询院校、专业、历史录取数据与招生计划；知识检索有依据时展示来源，缺证据/数据/检索资产异常时明确降级或拒答。
- **数据浏览**：Vue 数据浏览器（当前 UI 仅支持省份、年份、科类）；Java Catalog 只读接口额外支持分数/位次筛选（`/api/v1/catalog/screen`），但 Vue UI 尚未接入该控件。
- **运营工作台**：管理数据质检任务与审核。
- **结构化复杂研究**：在完成授权数据、模型、Sandbox 与审批策略配置的标准运行时提交请求；低风险范围由服务端确定性策略自动授权，高风险仍需独立运营审批，完成后仅返回经校验的汇总报告。
- **不做什么**：当前没有面向用户的真实志愿清单审核入口；管理端合成决策卡仅用于规则回归与评测，不构成个人方案审核或录取建议。

## 3. 当前系统总体架构

下图是**标准正式运行时**拓扑；合成评测、实验性能力与可选组件不画作已上线架构（见 §7 与 [架构文档](docs/architecture/README.md)）。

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
    SQL --> Evidence[Evidence Gate 来源与质量校验]
    RAG --> Evidence
    Evidence -->|通过| Persist[持久化最终答复]
    Evidence -->|拒绝| Fallback[确定性模板 / 拒答]
    Fallback --> Persist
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
    ReadSQL --> Verify[独立证据 / 范围校验 / 宿主 Oracle]
    Sandbox --> Verify
    Verify -->|私有汇总报告| Journal

    API --> MySQL[(MySQL)]
    Catalog --> MySQL
    API --> Redis[(Redis)]
    Gateway --> Redis
    Worker --> MySQL
```

`classify_request` 给出七条互斥路径（`SQL_FACT / POLICY_RAG / PERSONALIZED_GRAPH / DETERMINISTIC_STAT / DYNAMIC_RESEARCH / CLARIFY / REFUSE`）。**只有 `DYNAMIC_RESEARCH` 真正改变调度**，`REFUSE` 抑制模型草稿，其余路径主要是可观测标签；`CLARIFY` 由 `profile_check` 的真实缺失槽位驱动。RAG 无证据时走 `REFUSE`，不会升级为研究。

## 4. 两条核心链路

**普通咨询（确定性 LangGraph）**：安全扫描与意图识别 → 结构化 SQL / 知识检索 → Evidence Gate（数字/实体/来源/结论矛盾校验）→ 通过则持久化，拒绝则确定性模板或拒答 → SSE 返回已持久化答复。政策/知识问题不会因画像不全被强制追问。

```mermaid
sequenceDiagram
    participant U as 用户 / Vue
    participant G as Java Gateway
    participant A as FastAPI
    participant L as LangGraph
    participant D as SQL / RAG
    participant V as Evidence Gate
    U->>G: 提交咨询
    G->>A: 转发 Chat SSE
    A->>A: 安全扫描与意图识别
    A->>L: 普通咨询准备
    L->>D: 结构化查询 / 知识检索
    D-->>V: 事实、来源或明确缺证据状态
    V->>A: 校验候选答复并持久化
    A-->>U: SSE 返回已持久化答复
```

**复杂研究（受控 Deep Agents）**：命中研究意图时 Chat 只做安全扫描并显示结构化表单入口，**不在该轮运行 SQL/RAG、模型或付费 Judge**；提交请求仍不启动模型。标准运行时在完成授权数据、模型、固定 Sandbox 镜像与审批策略配置后默认开放：`research_gate()` 缺配置时返回显式原因；低风险范围由服务端确定性策略自动授权并同事务写审计，其余保留独立运营审批；进程内 Supervisor 只领取已批准任务，经既有 `execute_approved` 路径执行，保留租约/隔离/超时契约。原生只读 Harness 与 Coding Sandbox 基准是回归/评测资产，**不是第二个默认聊天引擎**。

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
    participant V as 独立校验 / 宿主 Oracle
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
            P->>J: PENDING_APPROVAL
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

生产环境仍未验收，industrial profile 启动时要求 `ADMISSIONS_RESEARCH_ENABLED=false` 并保持关闭；标准无 Key 演示也不执行真实模型研究。开关、前置条件与授权审计见[私有复杂研究 TaskRun](docs/admissions-research-taskrun.md)。

## 5. 核心技术设计及工程权衡

- **确定性优先**：录取数字来自 SQL，政策答案来自引用证据；模型草稿被硬证据门拒绝时，用确定性模板完成同一任务，而不是继续让模型改写。代价是回答更模板化，收益是事实可追溯、成本可预测。
- **Evidence Gate 为子句粒度的、以证据为锚的规则集**：做数字/实体/来源/结论矛盾检查（如“引用正确但结论反转”），并**具备否定感知**（`不意味着 / 不是 / 并非 …`），避免把正确否定句误杀。它不是通用语义蕴含，开放结论仍需 Judge/HITL（这是已测限制，不是已解决）。
- **受控研究 + 信任边界**：研究是独立、受门禁的路径（授权 → Journal/租约/CAS → Deep Agents → Sandbox → 宿主 Oracle），模型不能自证完成；提交与查询分离、会话归属、幂等。
- **数据与记忆分层**：SQL 与已校验来源回执是招生事实的唯一权威；会话历史、摘要、偏好是低信任上下文，不能覆盖证据。语义长期记忆默认 **OFF**——真实 A/B 未显示稳定增益且输入 token 约 +37%。
- **上下文/技能**：受限会话上下文与快照、显式 Skills 可选；均不作为招生证据。

## 6. Java 数据读写业务与 Python AI 协作

- **Java 读路径（Catalog）**：`/api/v1/catalog/**` 只读，使用只读账号与 SELECT-only 连接池，返回院校/专业/历史分数/招生计划与屏蔽敏感字段的多条件筛选。
- **Java 写路径（导入治理）**：招生数据 **导入 → 校验 → 审核 → 事务发布**；状态机 `DRAFT / VALIDATING / VALIDATION_FAILED / PUBLISHED / REJECTED`，坏批次可 reject 关闭；发布是单事务、全有或全无，`PUBLISHED`/`REJECTED` 为终态；丢失响应后以同一 `X-Request-Id` **只读重放**已提交 publish log（不重复 upsert/审计），不同 id 仍返回 `409 PUBLISH_ALREADY_COMMITTED`。合并前在浏览器不可见，发布后才进入共享读路径。
- **Python AI**：会话鉴权、Chat/SSE、数据与运营 API、LangGraph 编排、Evidence Gate/Fallback、研究编排与校验。
- **协作边界**：**每类业务写只有一个 owner（Java）**；Python 只消费已发布数据。跨语言闭环由 `java-compose-smoke` 断言（Java publish → MySQL → Python catalog 读取一致）。详见 [Java 微服务](docs/java-microservices.md) 与 [导入治理](docs/business/admissions-import-governance.md)。

## 7. 最有价值的验证结果

以下均在**合成数据**上，附真实版本/分母/限制；完整索引见 [`docs/evaluation/INDEX.md`](docs/evaluation/INDEX.md)。禁止把下列任一数字表述为真实招生准确率、人工盲审或生产验证。

| 能力 | 关键结果（含分母） | 边界 |
|---|---|---|
| 确定性优先（冻结 22 例困难集，干净 `d0528b8`） | 默认产品配置 **22/22**（12 确定性、6 模型路径、6/6 首过、0 降级、30 calls、93.9s）；模型路径消融 **22/22**、16/18 首过、90 calls、298.9s | 22/22 是冻结回归成功率；**90→30 calls、298.9→93.9s 是成本/时延轴（两臂都 22/22），不是准确率提升**；`independence=false` |
| Evidence Gate | **32 条确定性探针**：应接受误杀 **0/17**、应拒绝误放 **0/15**；G04.3 **16 条真实候选**全部正确、误杀 0/16、误放 **N/A（无错误候选）** | 两个实验分开报告；16 条候选**未验证错误拦截**；`ADV-POL-16` 为**正确草稿被否定词表误杀**，已修复并回归 |
| Java 业务 | **Catalog 85 + Gateway 8 JVM unit + 24 真实 MySQL IT**（精确 SHA `a79095e`；0 failed/skipped）；导入→审核→原子发布、丢响应幂等重放、跨语言读取断言 | 历史 `a3e261c` 为 80/18、`v3.3.0` 为 77/16；合成数据，非生产 SLA |
| 全栈可靠性（故障注入） | 暂停 MySQL：`/api/v1/health` **13.7s → 0.63s**、`/health/live` 6s 超时 → 0.005s，liveness 恢复；合并后 CI/Java/CodeQL 全绿 | 本地/CI 最小栈，非生产 HA/SLO |
| Deep Agents 受控研究 | 6 个范围：**3 完整 / 2 部分 / 1 预期拒答**，5 次 Sandbox，宿主独立校验；12 条正式：10/1/1 | **保留反面结论**：结构化范围内相对固定 Workflow **无准确率/契约优势**，成本/时延更高；预期拒答范围（DYN-06 / RES-012）的底层任务状态为 **FAILED(`no_admission_history`)**，由评测器按业务结果归类为预期拒答；非生产 |
| 30 条合成开发 holdout（诊断） | 系统 **23/30**（5 部分 / 2 不安全）、模型路径交付 **9/17**、正式聚合严格首过 **9/17=52.94%**（9/9 为可观测 `rewrite_attempts` 的成功子集）、澄清 3/3、拒答 6/8、回退 5；回归 **6/8**（另一次实验） | dirty 诊断（`a3e261c`），非干净 master、非准确率、非独立盲测；已由 Owner Xander 签署 `human.review`（2026-12-08，owner-attested） |

评估指标与 Bad Case 的完整口径见 [`docs/evaluation/INDEX.md`](docs/evaluation/INDEX.md) 与 [`docs/PROJECT_STATUS.md`](docs/PROJECT_STATUS.md)；本文不逐日罗列历史测试计数。

## 8. 快速运行及可复现演示

### 8.1 无模型密钥的本地全栈演示（推荐）

需要 Python 3.10/3.11、Docker Engine 与 Docker Compose v2.24+。启动 Java Gateway/Catalog、FastAPI、Vue 静态前端、MySQL、Redis 与质检 Worker；使用合成数据，不需要 API Key。

```bash
git clone https://github.com/Xander-Xai/Gaobao-Advisor.git
cd Gaobao-Advisor
python -m pip install -e .
GAOBAO_ADMIN_PASSWORD='choose-a-strong-password' python scripts/setup_full_env.py
python scripts/compose_standard.py --project-name gaobao-demo up --build -d
```

`setup_full_env.py` 生成权限 `0600` 的 `.env.full`；管理员密码由 `GAOBAO_ADMIN_PASSWORD`（或 `--admin-password`）提供，脚本只写入 PBKDF2 哈希，明文不落盘、不写 stdout/CI 日志。访问：

| 服务 | 地址 |
|---|---|
| Web 应用 | <http://localhost>（可用 `GAOBAO_HTTP_PORT` 改端口）|
| 数据浏览器 | <http://localhost/data> |
| 运营工作台 | <http://localhost/admin> |
| 健康状态 | <http://localhost/api/v1/health> |
| FastAPI OpenAPI | <http://localhost/docs>（仅 Python FastAPI 路由）|

```bash
curl -fsS http://localhost/api/v1/health
curl -fsS 'http://localhost/api/v1/data/overview'
curl -fsS -X POST http://localhost/api/v1/knowledge/search \
  -H 'Content-Type: application/json' \
  -d '{"query":"平行志愿的投档规则是什么"}'
```

健康状态应标记 `SYNTHETIC_DEMO`；无模型密钥时普通咨询使用确定性模板并显式标记降级。Vue → Gateway → Java Catalog → MySQL 的筛选/跨页/来源核对见[干净环境复现证据](docs/validation/demo-closeout-20261202.md)。停止服务并保留数据卷：`python scripts/compose_standard.py --project-name gaobao-demo down`（`down --volumes` 才删除本项目演示数据）。

### 8.2 可选真实模型开发模式

```bash
python -m venv .venv && source .venv/bin/activate
python -m pip install -e '.[dev]'
python -m scripts.seed_demo_data --db data/demo.db --reset
export DATABASE_URL=sqlite:///data/demo.db
export LLM_API_KEY='由你本地提供'
export LLM_BASE_URL='https://api.example.com/v1'
export LLM_MODEL='your-model-id'
uvicorn server.main:app --reload
```

MiniMax（OpenAI 兼容，按量付费）研究预设：`RESEARCH_LLM_PROVIDER=minimax-m3`（`MiniMax-M3`）或 `minimax-m3-flash`（`MiniMax-M3.1-Flash`），国内站 `https://api.minimax.cn/v1`、国际站 `https://api.minimax.io/v1`，以 Key 所属平台为准。复杂研究链路使用独立变量（`RESEARCH_LLM_PROVIDER/RESEARCH_LLM_API_KEY/RESEARCH_LLM_BASE_URL/RESEARCH_LLM_MODEL` 等），不覆盖普通 Chat/Judge 的 `LLM_*`。普通 Chat 保留修复前的 YAML 解析与配置优先级。前端另开终端 `cd frontend && npm ci && npm run dev`（默认 <http://localhost:3080>）。`LLM_API_KEY` 不要写入 shell 历史、截图、日志或仓库。

### 8.3 契约与可复现研究 Demo

研究入口在完成配置的标准运行时默认开放；缺任一前置（数据集、Journal、模型、固定镜像、审批策略、凭据）时 Web 入口列出具体原因，不伪造进度或结果；industrial profile 启动时要求主开关为 `false`。可在无外部模型调用下复现路由、能力门、授权审计、会话隔离、幂等与私有报告契约：

```bash
python -m pytest tests/test_research_default_governance.py tests/test_chat_research_runs.py -q --no-cov --override-ini addopts=''
```

这些测试用隔离数据库与确定性回执覆盖服务端策略与生命周期；**不是**真实 Deep Agents 模型表现、真实招生数据质量或生产 UAT。本地无研究模型密钥、固定 Sandbox 镜像或授权真实数据，因此真实验收在此环境为 `BLOCKED`，不是通过。

### 8.4 工业部署候选（非生产许可）

使用授权真实数据的部署是**候选合同**，不是生产许可；须先满足数据来源、隐私、TLS、凭据、备份恢复、可用性与实际业务验收门禁。环境文件、外部 MySQL/Redis、独立迁移、manifest pin 与 Java Catalog 凭据要求见[工业部署与发布门禁](docs/architecture/industrial-release-contract.md)。下列命令仅用于候选配置验证，不是本轮执行过的生产部署，也不构成开放公网许可：

```bash
docker compose --env-file .env.industrial -f docker-compose.industrial.yml config --quiet
docker compose --env-file .env.industrial -f docker-compose.industrial.yml up --build -d
curl -fsS http://127.0.0.1:8088/api/v1/health/ready
docker compose --env-file .env.industrial -f docker-compose.industrial.yml down
```

## 9. 生产边界、合成数据说明、文档导航与许可

状态含义互不替代：`IMPLEMENTED`（代码存在）/ `INTEGRATED`（接入正式调用链）/ `VERIFIED`（指定测试通过）/ `MERGED`（在默认分支）/ `PRODUCTION_VALIDATED`（真实生产验收）；未测标 `NOT_MEASURED`。合成测试**不**证明真实模型质量、真实招生准确率、数据授权或生产可用。

| 能力 | 实现 / 集成 | 已验证范围 | 未验证边界 |
|---|---|---|---|
| 普通咨询与来源治理 | IMPLEMENTED / INTEGRATED / MERGED | 合成 SQL/RAG、证据与拒答回归 | 真实招生结论与用户效果 `NOT_MEASURED` |
| Chat 复杂研究入口 | IMPLEMENTED / INTEGRATED / MERGED | 路由七路径、能力门、自动授权审计、会话归属、幂等、Supervisor、私有报告确定性契约 | 真实数据/生产 UAT 未完成 |
| Evidence Gate / Fallback | IMPLEMENTED / INTEGRATED / VERIFIED | 32 条合成探针 0 误杀/0 误放；16 条真实候选 16/16；否定词误杀已修 | 通用语义蕴含、独立人工 Gold 未完成 |
| LLM 资源治理 | IMPLEMENTED / INTEGRATED / VERIFIED（本地配额） | Redis Lua 共享 RPM/TPM/并发 + TTL 租约 + 任务预算 | 真实供应商配额/429/账单 `NOT_MEASURED` |
| 语义长期记忆 | IMPLEMENTED；默认 OFF | 身份/写入/筛查/去重/TTL/删除/检索/受限注入 | 真实身份绑定与效果；真实 A/B 无稳定增益 +37% token |
| Deep Agents Harness | IMPLEMENTED / INTEGRATED / VERIFIED（合成） | 授权研究 Worker、受限工具、独立校验；6 范围 3/2/1 | 更大规模稳定性、独立账单对账、生产 UAT |
| Context / Session Snapshot | IMPLEMENTED / INTEGRATED | 合成全栈快照与隐私负例 | 真实记忆收益、生产隐私验收 |
| Sandbox | IMPLEMENTED / INTEGRATED（研究分析范围） | CI Docker 安全负例与合成分析 | 多租户生产隔离 |
| Java / FastAPI / Vue 全栈 | IMPLEMENTED / INTEGRATED / MERGED | Python/Vue/MySQL/Redis/Compose smoke；Java 读写路径与真实 MySQL IT | 真实业务部署、容量/SLO |

**合成数据**：仓库随附演示数据与知识语料均为合成内容，标注 `SYNTHETIC_DEMO` / `EVAL_SYNTHETIC_ONLY`；不得加入真实学生记录、私有会话、凭据或无再分发权的第三方内容。生产、真实数据授权、独立人工 Gold 与 UAT 仍是独立门禁，当前 **HOLD**。

**文档导航**（单一权威入口）：

- [项目 README](README.md) — 本文件：介绍与导航。
- [当前实现、验收与生产状态](docs/PROJECT_STATUS.md) — 唯一动态状态入口。
- [评测指标与原始证据索引](docs/evaluation/INDEX.md) — 唯一评测口径入口。
- [系统架构与模块职责](docs/architecture/README.md) · [产品能力与边界](docs/architecture/product-capabilities-and-boundaries.md) · [模块责任与工程验收](docs/architecture/module-responsibilities-and-acceptance.md)
- [私有复杂研究 TaskRun](docs/admissions-research-taskrun.md) · [Chat 请求与报告](docs/admissions-research-private-report-20261125.md)
- [开发与贡献](CONTRIBUTING.md) · [测试 / Eval 手册](benchmarks/README.md) · [文档地图](docs/README.md)
- [数据库结构](docs/database-schema-matrix.md) · [Java Catalog/导入治理](docs/java-microservices.md) · [工业部署与发布门禁](docs/architecture/industrial-release-contract.md)
- [安全政策](SECURITY.md) · [隐私边界](PRIVACY.md) · [数据许可](DATA_LICENSE.md) · [版本变更](CHANGELOG.md)
- [仓库结构与源码导航](#10-仓库结构与源码导航) — 目录地图与四条核心源码阅读路径。

**版本与许可**：应用版本由 [`server/__init__.py`](server/__init__.py) 定义（当前 `3.4.2`）；发布版本与变更见 [CHANGELOG.md](CHANGELOG.md)，最新 Release 为 [`v3.4.2`](https://github.com/Xander-Xai/Gaobao-Advisor/releases/tag/v3.4.2)。**当前 tree 的演示数据是合成的；历史提交/隔离评测资产包含第三方衍生数据，其再分发权利未经验证**（见 [DATA_LICENSE.md](DATA_LICENSE.md) / [SECURITY.md](SECURITY.md) / [Issue #58](https://github.com/Xander-Xai/Gaobao-Advisor/issues/58)），且不授予任何再分发权利。生产验收仍为 **HOLD**。代码采用 [MIT License](LICENSE)；演示数据与合成语料授权见 [DATA_LICENSE.md](DATA_LICENSE.md)，第三方归属见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。MIT 代码许可不授予再分发使用者导入的第三方招生数据或语料的权利。

## 10. 仓库结构与源码导航

本节只描述**真实文件树**与**已存在的阅读入口**，不虚构调用关系；正式 / 实验 / 历史 / 可选能力的边界以 [`docs/architecture/formal-vs-labs.md`](docs/architecture/formal-vs-labs.md) 与 [`docs/PROJECT_STATUS.md`](docs/PROJECT_STATUS.md) 为准。

### 10.1 目录地图

| 目录 | 关键真实文件 | 职责 |
|---|---|---|
| [`server/`](server/) | [`server/main.py`](server/main.py)、[`server/routes/chat.py`](server/routes/chat.py)、[`server/graph/graph.py`](server/graph/graph.py)、[`server/agent/`](server/agent/)、[`server/services/llm_governor.py`](server/services/llm_governor.py) | Python API、Agent、LangGraph、工具与运行时。 |
| [`java-services/`](java-services/) | [`java-services/gateway/`](java-services/gateway/)、[`java-services/catalog/`](java-services/catalog/) | Gateway 与 Catalog 读写业务（导入→校验→审核→事务发布；只读目录）。 |
| [`frontend/`](frontend/) | [`frontend/src/main.js`](frontend/src/main.js)、[`frontend/src/views/ChatView.vue`](frontend/src/views/ChatView.vue) | Vue 3 + Vite 前端入口（对话 / 数据浏览 / 运营工作台）。 |
| [`db/`](db/)、[`migrations/`](migrations/) | [`db/models.py`](db/models.py)、[`db/database.py`](db/database.py)、[`migrations/versions/`](migrations/versions/) | 数据模型与 Alembic 迁移。 |
| [`config/`](config/)、[`deploy/`](deploy/)、[`monitoring/`](monitoring/) | [`config/loader.py`](config/loader.py)、[`deploy/jdcloud/`](deploy/jdcloud/)、[`monitoring/prometheus.yml`](monitoring/prometheus.yml) | 配置加载、部署候选与可观测性（Prometheus/Loki/Grafana）。 |
| [`scripts/`](scripts/) | [`scripts/seed_demo_data.py`](scripts/seed_demo_data.py)、[`scripts/validate_governor_fail_closed.py`](scripts/validate_governor_fail_closed.py) | 工程初始化、数据导入与运维/校验脚本。 |
| [`tests/`](tests/) | [`tests/test_formal_labs_boundary.py`](tests/test_formal_labs_boundary.py)、[`tests/conftest.py`](tests/conftest.py) | 正式回归测试（含正式/实验边界断言）。 |
| [`benchmarks/`](benchmarks/) | [`benchmarks/README.md`](benchmarks/README.md)、[`benchmarks/evidence_gate_probes.py`](benchmarks/evidence_gate_probes.py) | 评测框架与实验脚本（合成 / 负载），非生产 SLA。 |
| [`artifacts/`](artifacts/) | [`artifacts/g04_3_20261207/evidence_gate_probes.json`](artifacts/g04_3_20261207/evidence_gate_probes.json) | 可核验的冻结评测证据；统一索引见 [`docs/evaluation/INDEX.md`](docs/evaluation/INDEX.md)。 |
| [`docs/`](docs/) | [`docs/architecture/README.md`](docs/architecture/README.md)、[`docs/evaluation/INDEX.md`](docs/evaluation/INDEX.md) | 架构、业务、运行与验证文档。 |
| [`legacy/`](legacy/) 及实验模块 | [`legacy/gaokao_data.py`](legacy/gaokao_data.py)、[`server/agent/`](server/agent/) 下 `synthetic_*` / `readonly_*` | 历史与实验代码：`legacy/admin.py`、`legacy/h5/` 为历史；`legacy/gaokao_data.py` 仍被 [`server/services/data_query.py`](server/services/data_query.py) 调用（活代码）。实验 Harness 不进入默认聊天引擎。 |

### 10.2 四条核心源码阅读路径

以下每条路径按真实调用顺序列出**已存在的关键文件**；不声称未实现的调用。

**路径 1 — 普通 Chat：请求 → Intent → LangGraph → SQL/RAG → Evidence Gate**

1. 请求 / SSE 入口：[`server/routes/chat.py`](server/routes/chat.py)（`chat` 与 SSE 生成器）。
2. 意图与七路径分类：[`server/agent/research_routing.py`](server/agent/research_routing.py)（`classify_request`）。
3. LangGraph 构图：[`server/graph/graph.py`](server/graph/graph.py)（`build_advisor_graph`），节点在 [`server/graph/nodes/`](server/graph/nodes/)。
4. 结构化查询：[`server/services/data_query.py`](server/services/data_query.py)；知识检索：[`server/services/rag.py`](server/services/rag.py)。
5. Evidence Gate：[`server/routes/answer_gate.py`](server/routes/answer_gate.py)（数值/实体/来源/结论矛盾与否定感知）。

**路径 2 — Research：授权 → Journal/Worker → Deep Agents → Sandbox/Oracle**

1. 能力门：[`server/agent/research_capability.py`](server/agent/research_capability.py)（`research_gate`）。
2. 服务端自动授权：[`server/agent/research_authorization.py`](server/agent/research_authorization.py)（`evaluate_auto_authorization`）。
3. 私有 Journal 与执行：[`server/agent/admissions_research_taskrun.py`](server/agent/admissions_research_taskrun.py)（`ResearchJournal` / `execute_approved`）。
4. Supervisor：[`server/agent/research_supervisor.py`](server/agent/research_supervisor.py)。
5. Deep Agents Harness：[`server/agent/admissions_deepagents.py`](server/agent/admissions_deepagents.py)。
6. 受限 Sandbox：[`server/agent/sandbox_runtime.py`](server/agent/sandbox_runtime.py)；独立校验 / 宿主 Oracle：[`server/agent/admissions_analysis_sandbox.py`](server/agent/admissions_analysis_sandbox.py)（宿主 `_expected()`，独立描述性统计 Oracle）。`server/agent/portfolio_sql_oracle.py` 是**仅合成数据**的 lab TaskRun Oracle，不是正式宿主 Oracle。

**路径 3 — Java 导入：导入 → 校验 → 审核 → 事务发布 → Python 读取**

1. 导入控制器：[`AdmissionImportController.java`](java-services/catalog/src/main/java/com/xsuperplay/gaobao/catalog/AdmissionImportController.java)。
2. 校验引擎：[`AdmissionValidationEngine.java`](java-services/catalog/src/main/java/com/xsuperplay/gaobao/catalog/AdmissionValidationEngine.java)。
3. 状态机与发布：[`AdmissionImportState.java`](java-services/catalog/src/main/java/com/xsuperplay/gaobao/catalog/AdmissionImportState.java)（`DRAFT/VALIDATION_FAILED/.../PUBLISHED/REJECTED`）、[`AdmissionImportService.java`](java-services/catalog/src/main/java/com/xsuperplay/gaobao/catalog/AdmissionImportService.java)（审核、单事务发布、`X-Request-Id` 幂等重放）。
4. Python 读取：[`server/services/data_catalog.py`](server/services/data_catalog.py)（只读读模型）、[`server/agent/catalog_research_adapter.py`](server/agent/catalog_research_adapter.py)（研究经 HTTP 读 Java Catalog）。

**路径 4 — Context/Memory → LLM Governor → 安全、预算与异常处理**

1. 会话上下文与压缩：[`server/agent/chat_context.py`](server/agent/chat_context.py)。
2. 语义长期记忆（默认 OFF）：[`server/semantic_memory.py`](server/semantic_memory.py)。
3. LLM Governor：[`server/services/llm_governor.py`](server/services/llm_governor.py)；受治理调用包装：[`server/services/llm_call_guard.py`](server/services/llm_call_guard.py)。
4. 安全中间件：[`server/middleware/security.py`](server/middleware/security.py)；任务预算与异常：[`server/agent/task_budget.py`](server/agent/task_budget.py)。

### 10.3 正式 / 实验 / 历史 / 可选边界

- **正式默认路径**：`server/routes/chat.py` + `server/graph/**`（普通咨询），`server/routes/chat_research_runs.py` → Supervisor → Deep Agents（受控研究）；边界由 [`tests/test_formal_labs_boundary.py`](tests/test_formal_labs_boundary.py) 断言。
- **实验 / lab-only**：`server/agent/synthetic_*`、`readonly_*`、`native_taskrun_harness.py` 等仅在实验 API / 评测中使用，不是第二个默认聊天引擎。
- **历史 / 兼容**：`legacy/agent.py`（弃用 Streamlit 入口）、`legacy/admin.py`、`legacy/h5/` 为历史；`legacy/gaokao_data.py` 例外——仍是活 SQL 数据访问层。
- **可选 / profile 门控**：复杂研究在 industrial profile 要求 `ADMISSIONS_RESEARCH_ENABLED=false`（见 [`server/industrial_runtime.py`](server/industrial_runtime.py)）；语义记忆默认 OFF；监控、语音、报告为可选组件。
