> **状态（2026-12-07 基线）：** Java 微服务（初版 PR [#89](https://github.com/Xander-Xai/gaobao-advisor/pull/89)，Squash `7c87686`）已合入 `master`，现为**标准架构的 Java Gateway/Catalog**。v3.3.0 在同一 Catalog 内引入招生导入写入域（读/写分池），G04.2 收口了非法批次拒绝与发布重放（详见下文章节与 [`business/admissions-import-governance.md`](business/admissions-import-governance.md)）。公网生产仍为 **NO-GO**；当前状态以 [`PROJECT_STATUS.md`](PROJECT_STATUS.md) 为准。

# Java 微服务增量扩展

状态：**标准架构的 Java Gateway/Catalog，含只读目录与独立的招生导入写入域**。Java 单元测试、真实 MySQL 集成、MySQL/Redis/Python 容器联调、两个网关共享限流、Redis/MySQL 故障恢复已在 GitHub Actions 实测通过；这些是合成数据与单主机 Compose 证据，不等于真实数据验证、跨主机高可用或公网生产验收。轻量 Python/SQLite 部署仅保留为开发和冒烟兼容。

## 架构

- Vue 3 -> Nginx :80 -> Java Gateway :8080
- Java Gateway -> /api/v1/catalog/** -> Java Catalog :8081（只读目录）
- Java Gateway -> /api/v1/admin/admissions/import-batches/** -> Java Catalog :8081（管理写入）
- Java Gateway -> /api/**（含 Chat SSE，排除上述两条 Java 路由）-> 原 Python FastAPI :8000
- Nginx /ws/** -> 404（在 Java/标准 profile 中关闭；基础 demo profile `nginx.demo.conf` 仍直接到 Python FastAPI，语音 WebSocket 不通过 Java）
- Java Gateway -> Redis 7（跨副本统一限流）
- Java Catalog 读路径 -> 现有 MySQL 8.4（`gaobao_reader`，参数化 SELECT，Hikari readOnly）
- Java Catalog 写路径 -> 同一 MySQL 8.4（独立 `gaobao_writer` 池，仅招生导入的 INSERT/UPDATE）
- 现有 Python Worker + Redis List + 事务 Outbox 继续使用，不复制任务队列。

Java Catalog 内部严格区分两条业务链：**读路径**（`/api/v1/catalog/**`，只读 SELECT，不写库、不调用模型）与**写路径**（`/api/v1/admin/admissions/import-batches/**`，导入 -> 校验 -> 复核 -> 事务发布到 `admission_scores`）。写路径使用独立最小权限写入账号，读路径的只读连接永不用于写入。

技术版本：Java 21，Spring Boot 4.0.9，Spring Cloud 2025.1.4，Gateway WebFlux，Spring JDBC，Hikari，Redis。

## 启动

需要 Docker Compose v2（`!reset []` 需要 v2.24+）；首先运行以下命令生成本地密码：

~~~bash
GAOBAO_ADMIN_PASSWORD="choose-a-strong-password" python scripts/setup_full_env.py
# If .env.full was created by an earlier revision, extend it in place:
python scripts/setup_full_env.py --add-java-reader
docker compose --env-file .env.full -f docker-compose.yml -f docker-compose.full.yml -f docker-compose.java.yml --profile full --profile java config
docker compose --env-file .env.full -f docker-compose.yml -f docker-compose.full.yml -f docker-compose.java.yml --profile full --profile java up --build -d
~~~

验证：

~~~bash
curl -i 'http://localhost/api/v1/catalog/schools?limit=2'
curl -i 'http://localhost/api/v1/catalog/schools/1'
curl -i 'http://localhost/api/v1/data/overview'
curl -i 'http://localhost/api/v1/health'
~~~

Java 新接口返回 items、total、count、next_cursor、has_more；查询参数为 q、province、level、school_type、limit（1—200）与 cursor。院校条目保留 special_type、data_source_note、is_synthetic，合成数据不得用于真实志愿决策。原 /api/v1/data/*、/api/v1/chat、管理员鉴权等逻辑仍由 Python 提供。

标准入口 `python scripts/compose_standard.py up --build -d` 启动 Java/MySQL/Redis；轻量 base 单独启动仅供兼容测试。标准部署中，配置通过 Compose `!reset []` 取消 Python API 8000 和静态前端 3080 的宿主机端口，外部 HTTP 入口只保留 Nginx 80。此处仍是无 TLS 演示；生产必须加入 HTTPS、访问控制和网络隔离。停机保留数据卷：

~~~bash
docker compose --env-file .env.full -f docker-compose.yml -f docker-compose.full.yml -f docker-compose.java.yml --profile full --profile java down
~~~

## 测试

本地 Java 单元测试：

~~~bash
mvn -f java-services/pom.xml -B -ntp verify
~~~

CI 门禁：`.github/workflows/java-services.yml`（`java-unit-tests` + `java-mysql-integration` + `java-compose-smoke`）在 Java/overlay/benchmark 相关文件变更时运行；`java-mysql-integration` 以真实 MySQL 8.4 跑 `AdmissionImportMySqlIT`（精确 SHA `a79095e` 为 24 项；历史 `a3e261c` 为 18 项；DB 缺失时 fail-closed）。`java-compose-smoke` 在真实 Compose 上执行 SSE/HMAC 透传、Java/Python 目录契约、MySQL SELECT-only、Nginx 双副本故障切换、Redis/MySQL 故障注入与恢复，并额外走完 **Java 写入链** create/validate/approve/publish，再用 Python 读取同一 MySQL 行做跨语言断言（`verify_java_compose_ci.sh`），上传 `java-python-load-evidence` artifact。CodeQL 覆盖 `java-kotlin`。

JUnit/H2（MySQL 模式）测试覆盖参数化 SQL、分页、cursor、来源标记；`AdmissionImport*Test` 覆盖状态机、校验引擎、写配置 fail-closed、幂等与 wire contract；网关测试验证限流 Key 不受 X-Forwarded-For 欺骗。上述单测不能替代 MySQL/Redis/Docker 的真实联调；跨语言读写一致性、Chat SSE 事件、鉴权透传、两个网关副本的共享限流、数据库和 Redis 故障与健康检查由 CI 的 `java-compose-smoke` 阶段自动覆盖。

## 招生历史查询接口（2026-12-02）

Catalog 在既有院校目录之外，新增确定性招生历史只读接口。所有查询参数化、游标分页、带稳定错误码，不调用模型，不写库，不改变 Python 数据接口契约。

~~~text
GET /api/v1/catalog/admissions
    province, year, subject_type, school_id, major_id,
    min_score_gte, min_score_lte, min_rank_gte, min_rank_lte,
    batch, limit (1-100, default 20), cursor
GET /api/v1/catalog/schools/{schoolId}/admissions
GET /api/v1/catalog/majors?q=&category=&limit=&cursor=
GET /api/v1/catalog/meta
~~~

- 响应为强类型 DTO（`AdmissionPage` / `AdmissionRecord` / `MajorPage` / `CatalogMeta`），JSON 使用 snake_case；每条录取记录保留 `major_id`（空表示院校线）、`data_source_note` 与 `synthetic`。
- 查询至少需要 `province`、`year`、`subject_type`、`school_id`、`major_id` 之一，否则返回 `400 SCOPE_REQUIRED`，避免无界全表扫描；非法年份、分数/位次范围、limit、cursor 分别返回稳定错误码。
- 统一错误信封 `{code, message}`；未预期异常只返回 `500 INTERNAL_ERROR`，不回显 SQL 或连接串。
- `/meta` 从 `dataset_snapshots` 读取数据版本、profile、合成标记与生成时间；导入数据集未登记时返回空版本而不是猜测。
- 前端数据浏览器新增“招生历史查询”面板，经同一 Gateway 路由调用该接口；Python `/api/v1/data/*` 仍是其原有契约所有者。

验证（2026-12-02，本地）：

- `mvn -f java-services/pom.xml verify`：Catalog 24 项（含真实 Spring 应用 HTTP snake_case wire contract）与 Gateway 8 项测试通过（2026-12-03 复跑为 BUILD SUCCESS）。这是 2026-12-02 只读路径的历史快照；写入域在精确 SHA `a79095e` 为 Catalog 85 + Gateway 8 单元、24 项 MySQL IT（历史 `a3e261c` 为 80 单元 + 18 IT），见下文章节与 [`docs/evaluation/INDEX.md`](evaluation/INDEX.md)。
- 真实 MySQL 8.4 + Redis 7 + Gateway：Catalog 与 Gateway readiness 均为 `UP`；经 Gateway 查询返回强类型录取记录、`total=1200`、`next_cursor` 与 `has_more`；`SCOPE_REQUIRED`、`INVALID_LIMIT`、404 均按统一信封返回。
- `EXPLAIN`：计数查询使用覆盖索引 `ix_adm_history_scope_rank`；院校历史使用 `ix_adm_lookup`；游标分页按主键范围扫描。
- 前端 `vitest` 130 项、`vue-tsc` 与 `vite build` 通过。
- 数据为验证用合成种子，不代表真实招生数据或生产 SLO。

### 本轮复核（2026-12-02，干净 worktree，无 Key）

在 `v3.1.3` / `d98853c` 的干净 worktree 上按 [`scripts/compose_standard.py`](../scripts/compose_standard.py)
启动标准全栈，逐项复核了既有招生查询，未拆服务、未新增技术栈。完整命令与回执见
[干净环境复现证据](validation/demo-closeout-20261202.md#java-admissions-read-path--scoped-deep-dive)。

- **参数约束**：`AdmissionQuery` 集中校验 `limit` 1–100（默认 20）、年份 2000–2100、
  分数 0–1000、位次非负、上下界顺序、文本长度与仅数字的 19 位游标；缺少任一
  `province/year/subject_type/school_id/major_id` 返回 `SCOPE_REQUIRED`。实测
  `limit=0` 返回 `INVALID_LIMIT`，错误信封为 `{code, message}`。
- **分页语义**：`ORDER BY a.id ASC` + `a.id > :cursor` 键集分页，`LIMIT limit+1`
  判定 `has_more`，`next_cursor` 为最后一条的行 ID；追加写不会造成跨页重复。
  实测 `province=示例省·甲&year=2025&subject_type=物理类&limit=2` 的 `total=16`，
  游标 27 → 87 返回不同行且 `total` 不变。
- **索引**：实时 `EXPLAIN` 显示范围计数命中覆盖索引 `ix_adm_history_scope_rank`
  （`Using index`），院校历史命中 `ix_adm_lookup`；与检查入仓的迁移一致。
- **只读边界**：`gaobao_reader` 仅被授予五张公开读模型的 SELECT；实测五表可读，
  `UPDATE schools` 与读取会话表 `conversations` 均被拒绝，根密码不进入 Catalog。

### Agent 侧真实调用（2026-12-03）

受管研究的历史维度可设置 `ADMISSIONS_RESEARCH_CATALOG_URL` 指向 Java Catalog
origin。`server/agent/catalog_research_adapter.py` 逐学校/年份调用
`GET /api/v1/catalog/admissions`，限制响应字节数、行数和总截止时间，拒绝分页、
越界、合成标记或与权威 SQL 投影不一致的结果；任一失败都会使研究失败，不会静默
回退到另一套同名计算。2026-12-03 的合成研究
`research_88338385e55ab6f71f5bcab3f8a8c244` 经该路径完成，Java 行与 SQL 证据
逐行一致后才进入 Sandbox 和独立 Oracle。

实机验证还覆盖：Java/MySQL/Redis Compose 的 SSE 透传、8 组 Java/Python 目录
parity、只读账号 5 张 SELECT 授权、Redis 停止时 Catalog 503 与恢复 200、MySQL
停止时 500 与恢复 200，以及两个 Gateway 副本共享 Redis 预算（20 次突发中
5×200、15×429）。本机无法路由到 Docker user-defined network，因此直接
container-IP 的 HA 检查未执行；上述故障与限流证据使用发布端口链路。
**OpenAPI 边界**：`/docs`、`openapi.json` 与 `openapi.yaml` 只描述 Python FastAPI
路由，不含任何 `/api/v1/catalog/**` 路径；Java Catalog 契约以本文档为准。

### 同省同科类历史位次对比（现有 Catalog 深化）

在**同一个 Catalog 服务**内增加一个只读对比端点，不新建服务、不新增技术栈、
不改变任何既有路由：

~~~text
GET /api/v1/catalog/rank-comparison
    province, subject_type, batch, from_year, to_year,
    school_ids (可选，最多 10 个，逗号分隔), limit (1-100, default 20), cursor
~~~

- **跨年可比范围**：`province`、`subject_type` 与原始 `batch` 必填，`from_year <= to_year`，
  年份在 2000–2100 且跨度不超过 `MAX_SPAN_YEARS=10`（否则
  `INVALID_SPAN` / `INVALID_YEAR_RANGE` / `SCOPE_REQUIRED`）。跨年**原始分数不可直接
  比较**（试卷、赋分与考生群体不同）；只把同一省份、同一科类、同一批次下的
  `min_rank` 当作**描述性相对位置信号**，响应中的 `comparability` 固定为
  `DESCRIPTIVE_ONLY_SAME_PROVINCE_SUBJECT_BATCH`，不构成趋势预测或录取结论。
  记录保留院校线或专业线及原始批次，调用方须按同粒度比较；十年只是查询上限，
  不证明跨年考试制度、科目组合或统计口径一致。没有数据依据时不判趋势，
  不得聚合成虚构的“院校位次”。
- **缺失数据**：`min_rank IS NULL` 的行**不进入** `items`（以免生成假的对比值），
  但以 `missing_rank_count` 单独计数并返回；`total` 为范围内有位次的行数。
  整个院校/专业/年份无记录时不会出现在这两个计数里；不要把无记录或空位次填 0。
- **游标**：与既有招生接口一致，`ORDER BY a.id ASC` + `a.id > :cursor` 键集分页，
  `LIMIT limit+1` 判定 `has_more`，`next_cursor` 为末行 ID。游标只用于同一组筛选；
  跨页没有快照，数据变化会影响 `total`。`school_ids` 去重后作为绑定参数。
- **MySQL 执行计划**：在合成全栈上执行
  下述带 JOIN 的分页查询。MySQL 8.4 的合成库上，`schools` 走 `name` 索引，
  `admission_scores` 走 `ix_adm_lookup`（`ref`），`majors` 走 `PRIMARY`（`eq_ref`）；
  仍有 `Using temporary; Using filesort`。`LIMIT` 限制输出，不限制扫描或排序的候选行。
  此执行计划不代表真实数据分布下的性能；有实测瓶颈再评估索引迁移。
- **只读边界**：复用 Catalog 现有 `gaobao_reader` SELECT 账号与
  `NamedParameterJdbcTemplate`；无新表、无写语句、无模型调用、无跨服务调用，
  Hikari 连接保持只读，根凭据不进入该服务。
- **回归**：`RankComparisonTest`（可比范围、缺失计数、游标、稳定错误码）与
  `AdmissionsControllerTest#rankComparisonEndpointIsBoundedAndReadOnly`；Maven 容器命令
  `docker run --rm -v "$PWD/java-services:/workspace" -w /workspace maven:3.9.11-eclipse-temurin-21 mvn -q test`。

~~~sql
EXPLAIN SELECT a.id, s.name, m.name, a.min_rank
FROM admission_scores a JOIN schools s ON s.id = a.school_id
LEFT JOIN majors m ON m.id = a.major_id
WHERE a.province = '示例省·甲' AND a.subject_type = '物理类' AND a.batch = '本科批'
  AND a.year BETWEEN 2023 AND 2025 AND a.min_rank IS NOT NULL AND a.id > 3
ORDER BY a.id ASC LIMIT 21;
~~~

## 多条件院校筛选接口（2026-12-05 新增）

在同一个只读 Catalog 内新增确定性筛选端点，服务普通咨询与 Agent 工具，不新建服务：

~~~text
GET /api/v1/catalog/screen
    province, subject_type (必填)
    from_year, to_year (可选，2000–2100，跨度≤10)
    school_id, major_id, batch
    min_score_gte/lte, min_rank_gte/lte
    level, school_type (院校属性)
    limit (1-100, default 20), cursor
~~~

- 返回 `items / count / total / next_cursor / has_more / query / missing_rank_count / provenance`；
  `min_rank` 为空的行仍返回但单独计数，绝不填 0 或推断；`provenance` 为数据集快照
  （版本、profile、是否合成、年份与省份词汇），不是录取结论。
- 校验集中在 `ScreeningQuery` 紧凑构造器，稳定错误码：`SCOPE_REQUIRED` /
  `INVALID_YEAR` / `INVALID_RANGE` / `INVALID_LIMIT` / `INVALID_SCORE` /
  `INVALID_RANK` / `INVALID_CURSOR`。
- 只读边界：复用 Hikari 只读连接与 `gaobao_reader` SELECT 账号；
  需要 `schools`、`admission_scores`、`majors`、`dataset_snapshots` 的 **只读**授权
  （见 `deploy/java/provision-reader.sh`）。无新表、无写语句、无模型调用。
- 回归：`AdmissionsRepositoryTest` 新增筛选/游标/校验三项，Maven `catalog` 共 **27/27** 通过。
- 真实 MySQL 联调（2026-12-05，`gaobao-java-smoke-mysql-1`，合成 1.1.0）：
  `GET /screen?province=示例省·甲&subject_type=物理类&from_year=2023&to_year=2025&limit=3`
  → HTTP 200，`count=3,total=3048,has_more=true,missing_rank_count=0`，
  `provenance.dataset_version=1.1.0`、`synthetic=true`。Python 只读适配器
  `server/agent/catalog_research_adapter.py::read_catalog_screen` 读取同一端点并过滤合成行
  （`synthetic_rows_filtered=50,total_reported=3048`）。
- 前端：`frontend/src/api/client.js::dataAPI.screenAdmissions` 调用该端点。
- 注意：若历史 smoke 库的 `gaobao_reader` 只被授予三张表，`meta`/`screen` 会因
  权限不足返回受控错误；应按 `provision-reader.sh` 的只读授权补齐，而不是给高权限账号。

## 招生导入写入路径（2026-12-06 合并）

写入路径与只读 Catalog 在**同一服务**内，但使用独立的 `writeDataSource` / `writeJdbcTemplate` / `writeTransactionManager`，业务细节以 [`business/admissions-import-governance.md`](business/admissions-import-governance.md) 为准。核心契约：

- **状态机**：`DRAFT → VALIDATING → VALIDATED → APPROVED → PUBLISHED`；`DRAFT`/`VALIDATION_FAILED` 可 `/reject`，`VALIDATED` 可 `/reject`；`PUBLISHED`、`REJECTED` 为终态。客户端不能直接设置状态，只能选择一条合法边。
- **校验契约**：`min_score` 必填；`avg_score`/`max_score` 可选，但存在时必须非空并通过 `0..1000` 范围与顺序校验；显式 null 返回 `400 SCORE_EXPLICIT_NULL`，缺 `min_score` 的行无效（`SCORE_REQUIRED`），未知导入字段返回 `400 UNKNOWN_IMPORT_FIELD`（不静默丢弃）。
- **权限**：`AdminAuthFilter` 按规范化路径校验 `operator`（create/validate）、`reviewer`（approve/reject）、`publisher`（publish）；路径经 `UrlPathHelper` 取应用内路径、百分号解码、去 matrix 参数（`;...`）后按最后一段判定，`publish;x` / `%70ublish` 不会降级成 operator；token 来自 `CATALOG_ADMIN_TOKENS`。HTTP IT 覆盖 operator publish `403` 与 publisher `200`。
- **发布事务**：`publish` 是单个 `@Transactional` 单元，先以 `(id, state, version)` 条件更新认领批次，再在首次写入前重跑同一校验契约（不信任暂存状态标志），然后逐行 `INSERT ... ON DUPLICATE KEY UPDATE` 到 `admission_scores`（可选列用 `COALESCE`，缺失值不覆盖历史值），最后写 `admission_publish_log` 与 `operation_audit_logs`。任一失败整体回滚：IT `publishFailureRollsBackEveryRowAndKeepsBatchApproved` 用 `BEFORE INSERT` 触发器在两次 upsert 之后制造失败，`MockitoSpyBean` 确认两次 upsert 已发生，批次仍为 `APPROVED`、version 不变，且无 publish log/audit/score 行残留。
- **幂等重放**：同一 `X-Request-Id` 重试已发布批次时，只读取已提交的 `admission_publish_log` 计数并返回同一结果，不重复 upsert、不再写审计；缺失或不同的 request id 返回 `409 PUBLISH_ALREADY_COMMITTED`。
- **发布前不可见**：暂存行只存在于 `admission_import_records`，`GET /api/v1/catalog/admissions` 在发布前观察不到，发布后才由 Java 读路径与 Python `/api/v1/data/*` 同时可见。

**验证（精确 SHA `a79095e`，tree `baf7d3e`，2026-12-09）**：

- JVM 单元（无数据库）：Catalog **85** + Gateway **8**，0 failures/errors/skips。历史 reviewed 基线 `a3e261c` 为 80 项（Catalog 72 + Gateway 8）；`v3.3.0`（`7f0c0a2`）为 77 项（Catalog 69 + Gateway 8）。
- 真实 MySQL 8.4 集成：`AdmissionImportMySqlIT` **24** 项，0 failed/skipped，MySQL **8.4.13**（`127.0.0.1:13306`，db `gaobao`，Alembic head `20261206_0013`），CI job `java-mysql-integration`。历史 `a3e261c` 为 18 项、`v3.3.0` 为 16 项。
- 精确 SHA 回执：[`docs/evaluation/java-exact-sha-20261209.md`](evaluation/java-exact-sha-20261209.md)。
- **跨语言断言**：`java-compose-smoke` 中 `scripts/verify_java_compose_ci.sh` 通过 Nginx -> Gateway -> Catalog 走完整 create/validate/approve/publish，再经 Python `GET /api/v1/data/scores` 读取同一 MySQL 行，断言 `min/avg/max_score` 与 `min_rank` 一致（`Java publish -> MySQL -> Python catalog: PASS`）。
- 以上均为合成种子与单主机 Compose 证据，不代表真实数据、生产 SLO 或公网可用性。

## 分布式机制及边界

启用 Java 叠加时，Nginx >=1.27.3 的共享 upstream zone 与 `resolve` 使用 Docker DNS 动态发现 java-gateway 副本。
`docker compose ... up --scale java-gateway=2 -d` 可在单宿主机将两个 Java 进程接入入口。
CI 会通过 Nginx 访问日志证实两个后端都收到了请求、停止其中一个后请求继续成功，并在不重启 Nginx 的情况下重新发现恢复的副本。仅验证单主机容器级故障切换，不等于多可用区高可用。

Spring Cloud Gateway 使用 Docker DNS 定位服务。自定义 `FailClosedCatalogRateLimiterGatewayFilterFactory` 不使用 Spring Cloud 默认 RedisRateLimiter 的故障放行路径，而是通过 Redis Lua（`TIME` + 原子读改写）执行令牌桶，Redis 故障/脚本失败/超时均返回 HTTP 503。Redis 令牌桶以 `gaobao:catalog:public:v2` 作为**所有匿名目录流量共享的全局 Key**：默认每秒恢复 20 Token，最多突发 40，耗尽返回 HTTP 429。此设计刻意不信任客户端可伪造的代理 IP 头；不是按用户的额度，会让不同用户互相影响。Redis 故障不能静默放行。实际副本均衡需要用压测证据验证；没有引入 Nacos/Eureka，不声称提供跨可用区高可用、分布式事务或生产 SLA。

Catalog 的**读路径**只执行 SELECT，Hikari 连接设为 readOnly；**写路径**使用独立的 `gaobao_writer` 池，只被授权招生导入所需的 `SELECT/INSERT/UPDATE`（`deploy/java/provision-writer.sh`），不持有 DDL 或越界写权限。Java overlay 先运行一次性 `catalog-db-init`，通过单独的根凭据完成 reader 与 writer 授权并在完成后退出；业务 Catalog 分别收到自己的 `CATALOG_READ_PASSWORD` 与 `CATALOG_WRITE_PASSWORD`，都不是 Python API 使用的写入账号，也不含 root。读授权仅覆盖 `schools`、`admission_scores`、`enrollment_plans`、`majors`、`dataset_snapshots` 五张公开读模型表的 SELECT；会话、记忆、审计与写/DDL 权限仍拒绝。写池缺配置时 fail-closed（不静默借用 reader，见 `CatalogDataSourceConfig`），只有显式 `CATALOG_WRITE_ALLOW_READER_FALLBACK=true` 才回退到 reader。CI 使用真实 MySQL 账号验证了 reader 五表可读、会话表不可读、UPDATE 与 CREATE TABLE 均被拒绝。新增或重建已有 `.env.full` 时使用 `python scripts/setup_full_env.py --add-java-reader`，不会重写已有数据库密码。不要将该演示网络视为公网生产网络。Redis/MySQL 不应映射到公网。生产还需 TLS、Redis 认证、审计、链路追踪和故障演练。

## 已取得的演示环境验收证据

2026-11-06（合并前，功能分支）：

- Java Maven 单元测试通过（移除旧 KeyResolver 后再次以当前分支 CI 为准）；Java + Python + MySQL + Redis 容器联调通过。
- 真实 SSE 会话 ID 和 HMAC Bearer 鉴权跨 Nginx -> Java -> Python 透传通过。
- 2 个网关实例共享 Redis 限流，20 次突发请求仅 4 次放行，两个实例均返回 429。
- Redis 断连时两个网关 readiness 和目录查询失败关闭，Redis 恢复后两个实例可再次查询。
- MySQL 断连时目录服务 readiness/查询失败，恢复后 Java 和 Python API 恢复。
- [完整故障测试与日志](https://github.com/Xander-Xai/gaobao-advisor/actions/runs/42167546309)、[原项目回归 CI](https://github.com/Xander-Xai/gaobao-advisor/actions/runs/42167551859)、[Java/Python/TS CodeQL](https://github.com/Xander-Xai/gaobao-advisor/actions/runs/42167551947)。

详细范围及尚未达到的生产门槛见 [2026-11-06 验收报告](audits/2026-11-06-java-distributed-acceptance.md)。

合并后复验（2026-11-07，head `558370f`，Squash `7c87686`）：`java-unit-tests` 与 `java-compose-smoke` 均 PASS，主 CI 与 CodeQL（Python / JavaScript-TypeScript / Java-Kotlin）全绿（[CI 42372475136](https://github.com/Xander-Xai/Gaobao-Advisor/actions/runs/42372475136)、[CodeQL 42372475181](https://github.com/Xander-Xai/Gaobao-Advisor/actions/runs/42372475181)、[Java Services 42372475149](https://github.com/Xander-Xai/Gaobao-Advisor/actions/runs/42372475149)）。合并后主分支再跑一次 Java Services（[run 42376544386](https://github.com/Xander-Xai/Gaobao-Advisor/actions/runs/42376544386)）亦 PASS。

## 可复现的性能验证

CI 在真实 Compose 服务上安装固定版本 Locust，执行以下工作负载（此处仅合成数据，不接入付费模型）：

- `CatalogUser`：Java Catalog /api/v1/catalog/schools，单网关与双网关均进行 50 用户对照；双网关还执行 100/200 用户。
- `PythonCatalogUser`：Python 分页列表 /api/v1/data/schools?limit=10，双网关 50/100/200 用户；Python 重聚合 overview 独立 50 用户样本，记录高负载瓶颈，不与分页数据混淆。
- `NoKeyChatUser`：Python /api/v1/chat SSE，双网关 5/10 用户，仅验证无真实 LLM Key 的模板/工作流路径。
- 收集 Locust CSV、p50/p95/p99、RPS、错误率、Docker stats CPU/内存采样，留存为 Actions artifact；结果不预设“优化后一定更快”，不声称已验证真实 LLM 的 P95。

在已启动的 compose 上运行（`--informational` 表示诊断性负载档位，零完成请求按无样本记录而非失败；CI 中所有负载档位都使用该模式）：

`python benchmarks/load/run_suite.py --scenario catalog --tiers 50,100,200 --duration 10 --label dual-gateway --informational`

CI 实际使用的档位与时长见 `scripts/verify_java_compose_ci.sh`（catalog/python 50–200 用户 8s、python-overview 50 用户 8s、chat 5/10 用户 8s）。

详细方法和容量风险解释见 [Java/Python 压测方法](performance/java-python-load.md)。

## 生产验收门槛

已在演示/Compose 环境验收（合成数据）：

- Maven、Compose config、Java 服务 readiness 全通过
- 老 Python API 与 SSE 未回归
- 分页、SQL 注入、错误码和数据 provenance 已核对
- 两个网关实例共享 Redis 限流且确实返回 429
- Redis/MySQL 不可用时有明确失败/降级表现

仍未完成（生产上线前置条件，代码合并不等于放行）：

- TLS/WAF、访问控制与网络隔离
- 真实招生数据授权、隐私与安全审查
- 专用凭据与密钥轮换、Redis ACL/TLS
- 跨主机/可用区 HA 与入口层容量、P95/SLO
- Java 依赖 SCA/SBOM 与镜像持续扫描

现有队列恢复边界详见 docs/superpowers/adr/ADR-008-mysql-redis-worker.md 和 ADR-009-redis-delivery-selection.md。
