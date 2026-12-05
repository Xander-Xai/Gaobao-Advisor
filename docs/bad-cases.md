# Bad Cases — Gaobao Advisor (interview-ready)

Each case is a real defect or boundary found in this repository, with source
anchors and honest limits. Synthetic/engineering evidence only; production is
**HOLD**. Do not claim real-student accuracy or production SLA.

---

## Case 1 — Research Worker had no Redis client (API/Worker governance split)

- **业务背景**: API 普通咨询与研究 Worker 都应经过同一个 Redis LLM Governor，共享 RPM/TPM/并发配额。
- **故障现象**: v3.2.0 研究 Worker 镜像缺少 Redis 客户端，Governor 在 Worker 侧静默回退到进程内 `LocalBackend`；API 与 Worker 的配额不再共享。
- **发现方式**: 检查研究 Worker 锁文件与镜像导入；对照 API 的 `detail=redis` 指标与 Worker 的 `local` 路径。
- **根因定位**: `requirements-research-worker.lock` / `Dockerfile.research-worker` 未安装 `redis`；`server/services/llm_governor.py` 在缺少驱动/URL 时可退化。
- **源码**: `server/services/llm_governor.py`、`requirements-research-worker.lock`、`Dockerfile.research-worker`。
- **修复方案**: Worker 锁文件固定 `redis==8.1.0` 并构建期 `import redis` 校验；要求 Redis 或 `fail_closed` 时选择拒绝型后端，运行期 Redis 错误也拒绝，不再静默退化。
- **替代方案**: 允许本地回退（被否决：会隐藏配额不一致，产生跨进程超卖）。
- **修复前后证据**: 修复前 Worker 记录为 LocalBackend；修复后 v3.2.1 正式入口真实 MiniMax 研究 8 次调用全部 `detail=redis` 准入、usage 结算、0 settle error；本轮 v3.2.2 复跑同样 8/8 Redis 准入。
- **技术权衡**: fail-closed 提高可用性成本，但保证付费调用不会绕过配额；开发期仍允许可观测的 `local_fallback`。
- **遗留限制**: 未验证真实供应商配额合同、真实 429、跨主机 Redis HA 与账单。
- **面试口述（30–60s）**: “两个进程要共享配额，就不能让任何一方悄悄退回本地限流；我把 Worker 依赖补齐，并在 fail-closed 模式下让缺 Redis 直接拒绝。”
- **可能追问**: 你怎么证明是同一个配额命名空间？Redis 挂了用户会怎样？为什么不在代码里再写一套限流？

---

## Case 2 — Deep Agents finished research but omitted submission

- **业务背景**: 复杂研究由 Deep Agents 规划/委派/生成分析代码，但最终证据必须由宿主校验，不能由模型自称完成。
- **故障现象**: 模型有时跑完两个固定 SQL 子图与沙箱分析，却没有调用 `submit_research`，导致 `unverified_finish`。
- **发现方式**: 研究回执中的 `host_finalized_submission` 与 `error=unverified_finish`；对比已生成的 receipt。
- **根因定位**: 提交是模型的一次工具选择，属于随机行为；但两个固定子图与独立 Oracle 已产出全部 receipt。
- **源码**: `server/agent/admissions_deepagents.py`（`submit_research`、host finalization）、`server/agent/admissions_research_taskrun.py`（`_execute_approved_under_lock` 只接受 `VERIFIED_RESEARCH`）。
- **修复方案**: Host Deterministic Finalization——当两个固定 receipt 与沙箱 `VERIFIED_DESCRIPTIVE_ANALYSIS` 都已存在而模型未提交时，宿主确定性完成提交，再由独立 Oracle 重算校验；不放松校验条件。
- **替代方案**: 让模型无限重试提交（被否决：不可控、浪费付费调用）。
- **修复前后证据**: 早期出现 `unverified_finish`；修复后 v3.2.0/v3.2.1/本轮均达到 `VERIFIED_RESEARCH`，6 个分析组、报告 HTTP 200。
- **技术权衡**: 把“是否调用工具”交给模型，把“证据是否成立”留在宿主；自主性与确定性在正确的层分开。
- **遗留限制**: 单机 SQLite journal + lease/CAS，不是分布式 exactly-once；崩溃恢复靠过期标记与人工对账。
- **面试口述**: “模型负责探索，宿主负责证据；模型忘了提交，宿主在 receipt 齐全时确定性收尾，但绝不跳过 Oracle。”
- **可能追问**: 宿主收尾会不会掩盖模型错误？失败了怎么恢复？为什么不直接让模型重试？

---

## Case 3 — 一分一段数据科类错配

- **业务背景**: 一分一段表按科类区分，跨科类引用会导致位次/分数事实错误。
- **故障现象**: 早期查询未按科类约束，历史 cross-check 出现 10/15 条错配。
- **发现方式**: 独立 SQL cross-check 与 57.82% 的键跨多 track 统计。
- **根因定位**: 查询条件缺少 `subject_type` 约束，SQL 返回了错误科类的行。
- **源码**: `server/services/data_query.py`、一分一段查询与测试 `tests/test_yi_fen_yi_duan.py`。
- **修复方案**: 查询强制带入科类约束，并加入回归用例；错配 10/15 → 0/15。
- **替代方案**: 让模型自行判断科类（被否决：事实错误不可交给模型）。
- **修复前后证据**: 修复前 10/15 错配；修复后 0/15。
- **技术权衡**: 数据正确性属于确定性 SQL，不属于模型能力；模型只做表达。
- **遗留限制**: 真实招生数据未公开/未授权；不得把 0/15 讲成模型准确率。
- **面试口述**: “这是业务事实错误，不是模型错误；我在 SQL 层加科类约束并用独立 cross-check 证明 0/15。”
- **可能追问**: 你怎么知道剩下没错？真实数据怎么办？为什么不在 prompt 里约束？

---

## Case 4 — Policy RAG 门禁误杀有效答案

- **业务背景**: 政策问答必须带可验证来源，防止编造；但过严门禁会把有效答案降级。
- **故障现象**: 模型答案因数字门禁/实体误判被确定性规则拒绝，回退到抽取式模板；部分有效答案被过度降级。
- **发现方式**: SSE `degraded` 事件、`review_reasons`、Judge 诊断与确定性门结果对照。
- **根因定位**: 硬性数字门禁与实体匹配过杀；Judge 只应作为诊断信号，不应代替硬规则。
- **源码**: `server/routes/chat.py`（REFUSE / degraded 分支）、`server/services/rag.py`、`quality/` 质量门。
- **修复方案**: 明确分层——确定性来源门禁用硬规则，Judge 仅诊断；无证据时确定性拒答；有证据但模型答案被拒时回退抽取式模板并标记 degraded。
- **替代方案**: 完全信任模型答案（被否决：会引入无来源断言）。
- **修复前后证据**: 本轮演示中 policy 问题 route `POLICY_RAG`、展示 sources，但模型答案被门禁拒绝后回退确定性模板并置 `degraded=true`；这是安全行为，也暴露“过杀”权衡。
- **技术权衡**: 安全性与可用性；宁可降级也不输出无证据断言。
- **遗留限制**: 无标准 Recall/MRR/NDCG；真实政策语料与独立标注缺失。
- **面试口述**: “我把 Judge 降级为诊断，硬门禁只管可验证性；代价是有些好答案会被降级，我选择可解释的安全。”
- **可能追问**: 误杀率高怎么办？怎么评估 RAG 质量？为什么不直接 rerank？

---

## Case 5 — Quality Worker 空闲假故障（本轮修复）

- **业务背景**: 质检 Worker 用 `BRPOP` 阻塞消费 Redis 队列，空闲时应安静等待。
- **故障现象**: 空闲时每 ~3 秒打印 `queue unavailable`，旧演示栈持续误报，最多额外 3 秒排队延迟。
- **发现方式**: 运行日志；源码 `socket_timeout=2` 与默认 `BRPOP timeout=2` 相等。
- **根因定位**: Redis 客户端读超时等于服务端阻塞窗口，空闲时先抛 `TimeoutError`，被统一当成 `QueueUnavailable`；原有测试用 `timeout=1`，未覆盖默认 `timeout=2`。
- **源码**: `server/admin/queue.py`（`_connect`/`dequeue`）、`server/admin/worker.py`（`_worker_loop`）、`tests/test_redis_worker.py`。
- **修复方案**: 客户端 `socket_timeout` 取 `max(5, timeout+2)`，保证严格大于阻塞窗口；空队列返回 `None`，真实读超时/传输异常仍抛 `QueueUnavailable`；增加确定性单元测试与真实 Redis 空闲回归。
- **替代方案**: 无脑吞掉所有 `TimeoutError`（被否决：会掩盖真实故障）。
- **修复前后证据**: 修复前默认参数下持续假告警；修复后真实 Redis 连续空闲 **602s / 299 次阻塞读 / 0 次故障**，运行中的 Compose Worker 无 `queue unavailable`。
- **技术权衡**: 超时余量增加极端网络卡顿时的一次故障检测延迟，但消除空闲假告警与空转。
- **遗留限制**: Worker healthcheck 仍只探 DB/Redis，未加队列新鲜度指标（本轮未扩大范围）。
- **面试口述**: “这不是 Redis 挂了，是客户端读超时和服务端阻塞时间相等；我把读超时抬到阻塞窗口之上，并且只把真正的超时当故障。”
- **可能追问**: 为什么 margin 是 2 秒？怎么区分空队列和真超时？为什么旧测试没发现？
