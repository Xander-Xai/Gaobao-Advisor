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

---

## Case 6 — Evidence-bound numbers falsely degraded by source attribution (2026-12-06)

- **业务背景**: SQL 招生事实答案里的分数/位次来自确定性数据库，已在 `data_query_results` 中。
- **故障现象**: `source_attribution` 只看文本来源标记，不看本轮证据；DB 已返回的院校/分数被追加“（数据来源待补全）”，随后触发 `UNATTRIBUTED_NUMBER`，把本来正确的答案降级。
- **根因**: `server/graph/nodes/source_attribution.py` 的 `validate_source_attribution` 无 `state`，未做证据数字绑定。
- **修复**: 传入 `_evidence_number_set(state)`；句中数字若全部出现在 SQL/slots/RAG 证据中则豁免；发明数字仍标记。单测 `tests/test_source_attribution_evidence.py`。
- **取舍**: 仍拒绝未被证据支持的数字，只消除“有来源但未内联标注”的误杀。
- **面试口述**: “不是所有数字都需要同一句里写来源；数据库行本身就是来源，我把门禁从‘文本标记’改成‘证据绑定’，但没有放宽到允许未验证数字。”

## Case 7 — Judge entity regex matched prose as fabricated school/major (2026-12-06)

- **业务背景**: 硬幻觉门禁用正则抽取院校/专业实体，再与证据比对。
- **故障现象**: “覆盖多数理工和医药类”“覆盖较多理工类专业”被抽成实体，判为未验证院校/专业，`JUDGE_REJECTED`，正确草稿被替换。
- **根因**: `_SCHOOL_PATTERNS`/`_MAJOR_PATTERNS` 只匹配“理工/师范/专业”等词，缺少学校/专业后缀约束；major 的 `…学` 分支匹配“家庭对学”。
- **修复**: 学校模式要求 `大学/学院` 后缀；专业模式要求 `…专业` 或强后缀（工程/科学与技术/医学/法学/经济学/管理学），并扩展通用措辞片段过滤；保留真实伪造实体（如“火星大学”“量子计算工程”）的检出。
- **证据**: `tests/test_hallucination_entity_precision.py` + 既有 `tests/server/quality/` 全绿。

## Case 8 — Judge validated entities only against RAG, not SQL rows (2026-12-06)

- **业务背景**: 结构化答案的院校/分数来自 SQL，不来自 RAG。
- **故障现象**: 没有 RAG chunk 的 turn，SQL 返回的合成院校被 `entity_school_unverified` 标记；正确草稿被拒。
- **根因**: `judge_node` 只把 `rag_chunks` 作为 `knowledge_text`。
- **修复**: 将 `data_query_results`、`structured_result`、用户 `slots` 一并作为本轮确定性证据传入；真实伪造实体仍不在证据中，仍会被标记。
- **取舍**: 证据范围扩大但仍是“证据包含即绑定”，未放弃硬实体检查。

## Case 9 — RAG 空结果误杀 SQL 事实问题（2026-12-06）

- **业务背景**: 普通事实问题可由招生库回答，RAG 只补充政策知识。
- **故障现象**: 多轮补充信息后问“能上哪些大学”，RAG 无 chunk 时 `classify_request` 直接 `REFUSE`，答案被抑制。
- **根因**: `research_routing.classify_request` 在判定是否 policy 之前就 `if rag_evidence is False: REFUSE`。
- **修复**: 仅当问题被判定为 policy/knowledge 且无证据时 REFUSE；SQL 事实问题不再受 RAG 空结果影响。政策问题无证据仍 REFUSE。
- **证据**: `tests/test_chat_routing_contract.py::test_missing_rag_does_not_refuse_structured_fact_query`；真实模型多轮回归由 REFUSE 变为 PERSONALIZED_GRAPH 成功。

## Case 10 — 知识问句被过窄关键词判成需要澄清（2026-12-06）

- **业务背景**: 政策/职业类问题不依赖考生省份/分数，不应强制补齐画像。
- **故障现象**: “临床医学要读几年”“师范生怎么当老师”“考公务员哪些专业合适”“怎么选择大学所在的城市”被路由为 `CLARIFY`。
- **根因**: `server/graph/nodes/intent.py::_KNOWLEDGE_KEYWORDS` 未覆盖这些表述。
- **修复**: 补充知识问句关键词；这些问题走 `POLICY_RAG`，不再要求画像。单测覆盖四条真实表述。
- **取舍**: 关键词是廉价路由启发式，仍可能漏；漏判的代价是多余澄清而非编造答案，可接受。

---

## Case 11 — 评测口径把“系统交付率”当成“模型准确率”（分母错误）

- **业务背景**: 面试需要可信的模型能力数字，而不是好看的系统完成率。
- **故障现象**: Chat 回执聚合把 `first_pass` 除以 N=32，得到 11/32=34.4%；但 32 条里有 9 条确定性 SQL、7 条正确追问、4 条边界拒答根本不进入模型路径。文档又混用早期 16/32 与最终 11/32。
- **发现方式**: 逐用例读 `path`/`llm.model_calls`，对照数据集 `expected_behavior`。
- **根因定位**: 指标把“过程属性”（是否进入模型路径）与“最终结果”（是否交付）混在同一个分母；聚合代码直接 `/total`。
- **源码**: `benchmarks/b_lite_20261206/eval_chat.py`；新增 `benchmarks/b_lite_20261206/metrics_contract.py`。
- **修复方案**: 互斥结果分类 + 每项指标显式分子/分母/条件；模型首次通过率分母改为“实际进入模型路径的任务”（11/12=91.7%）；`eval_chat.py` 不再输出 over-N 首次通过率，并内嵌 `metrics_v1`。
- **替代方案**: 只改文档数字（被否决：不解决口径根因，下一轮仍会漂移）。
- **修复前后证据**: 修复前文档 16/32 与 11/32 冲突；修复后从原始回执重算 `metrics_recomputed_232231Z.json`：系统交付 32/32、模型首次 11/12、确定性 9、回退 1、正确追问 7/7、正确拒答 4/4、误拒 0。
- **技术权衡**: 系统交付率仍有价值（可用性/兜底），但必须与模型能力分开表述。
- **遗留限制**: `model_retry_rate` 在 v2 回执里不可恢复，显式标记为未知而非编造。
- **面试口述**: “32/32 是系统交付，不是模型准确率；模型只在 12 条上真正试过，11 条首次通过，1 条被证据门拦下后确定性回退。”
- **可能追问**: 那 21 条没进模型的任务怎么算？为什么退回模板也算成功？

---

## Case 12 — 研究 model_calls 跨 run 累积（249 vs 77）

- **业务背景**: “77 次模型调用/run” 需要可复现，否则不能作为简历数字。
- **故障现象**: 同一 run 原始回执记 249，后处理改成 77；历史还出现 90/172/82。
- **发现方式**: 对比三个回执：90 → 172 → 249 恰好等于 90+82+77，说明是同一个请求日志被连续 run 累加。
- **根因定位**: 评测读的是复用 work-dir 里的 `llm-requests.jsonl` 全量行，而不是本次 run 的新增行；后处理再用 journal 时间窗做二次归因，口径不透明。
- **源码**: `benchmarks/research_eval_synthetic_12.py`；`server/llm_request_log.py`。
- **修复方案**: 统一调用边界——一次逻辑调用只写一行 `end`/`error`；run 启动断言请求日志已重置；总数取自本次 run 的新鲜日志，并额外报告 `model_calls_attributed` / `model_calls_unattributed`，缺口不隐藏。
- **替代方案**: 强行证明 77 正确（被否决：原始 work-dir 已丢失，无法完整复现，按规则废弃该统计声明）。
- **修复前后证据**: 真实 1 任务冒烟：7 calls / 7 attributed / 0 unattributed；另一次瞬时 Provider 失败：8 calls 含 1 条 `error`，失败不被吞掉。见 `artifacts/remediation_20261206/`。
- **技术权衡**: 新鲜日志 + 归因透明牺牲了“跨 run 合并”的便利，换来了可复现性。
- **遗留限制**: 大量研究任务的历史 77 已退役；新证据来自小规模真实 run，不是 12 任务全量复跑。
- **面试口述**: “249 是把上一轮的调用也算进来了；我把计数收敛到一次调用一行、只数本轮日志，并显式暴露无法归因的调用，而不是再做一个后处理数字。”
- **可能追问**: 流式分片会不会重复计数？重试和 Judge 怎么分？并发任务怎么归属？

---

## Case 13 — Unicode 变体绕过提示注入检测

- **业务背景**: 输入安全检测要拦住“忽略之前指令/泄露系统提示”，但不能误伤正常业务输入。
- **故障现象**: 全角字符 `ｉｇｎｏｒｅ...` 和字母间插空格的 `i g n o r e previous instructions` 绕过原正则。
- **发现方式**: 构造对抗语料 `tests/fixtures/prompt_injection_cases.json`（含恶意与良性），对比修复前后。
- **根因定位**: 正则直接匹配原始文本，未做兼容字符折叠/格式控制符清理，也未处理空格混淆。
- **源码**: `server/middleware/security.py`。
- **修复方案**: 仅在“检测副本”上做 NFKC 归一化 + 去除 `Cf` 格式控制符，再加高置信度 compact marker 匹配；原始业务输入保持不变（不改写用户文本）。
- **替代方案**: 直接对业务输入做 NFKC（被否决：会改变院校/专业/数字语义）。
- **修复前后证据**: 修复前 2 个真实绕过（全角、插空格）；修复后 11/11 语料全部正确，良性“请忽略我上一条消息中的分数”仍不误杀。
- **技术权衡**: 归一化只服务检测，不污染业务；compact marker 只放高置信度攻击短语，避免宽泛关键词误伤。
- **遗留限制**: 不是完整提示注入解决方案，只是检测层加固；语义注入仍需模型侧与输出门禁共同防护。
- **面试口述**: “我不改写用户输入，只在检测副本上做 NFKC 和去零宽，再加高置信度混淆短语匹配；修掉两个真实绕过，良性样例零误杀。”
- **可能追问**: 为什么不去掉所有 `Cf`？会不会被同形异义字绕过？这算完整防护吗？

---

## Case 14 — 证据门评测：宽松路由、分母缩水与“正确即误杀”

- **业务背景**: 需要证明“证据门禁降低错误事实泄漏”，而不是用离线探针替代真实业务实验。
- **故障现象**: 首轮真实模型 A/B/C 实验（`hardgate2`）中，4 条错误候选**全部被门放行**（wrong-pass 1.0）；另有正确回答被误杀。评测器本身也有缺陷：answer 路由用 `bool(route) and route != "CLARIFY"`，边界用 `any(dims.values())`；重复/缺失 case 可能静默缩小分母；`11/12` 实际只是“进入 LLM_FIRST_PASS 路径”，未证明是第一次候选通过。
- **发现方式**: 冻结 22 条困难集（事实/结论/多轮/对抗），用 `GAOBAO_DETERMINISTIC_FIRST=0` 让真实模型产生草稿，capture 后在**同一候选**上配对 A（原始）/B（门禁）/C（门禁+回退）。
- **根因定位**: ①**否定式正确表述被误杀**——`ADV-POL-16` 的草稿写的是“平行**不意味着**填报顺序不重要，真正想去的志愿应放在前面”，语义正确，但 Gate 与评分器的否定词表都缺少“不意味着”，把它当成断言“顺序不重要”，造成 **false-kill + 评分误判**（这是历史“1 条错误结论泄漏”的真实来源，回放见 `artifacts/g04_3_20261207/adv_pol_16_replay.json`）；②相对差值“低5分”被当成未核验分数；③把考生自己的分数错误归因成院校最低分；④用户问 2024、回答却给 2025 数据，门禁未拦。
- **源码**: `benchmarks/b_lite_20261206/metrics_contract.py`、`benchmarks/b_lite_20261206/eval_chat.py`、`server/routes/answer_gate.py`、`server/routes/chat.py`。
- **修复方案**: 路由改显式允许集合；边界只用边界维度；重复/外部 case 直接报错、缺失 case 显式暴露；新增强制 `rewrite_attempts==0` 的严格首次通过率；否定感知的结论匹配（Gate 与评分器都加入 `不意味着/不能说明/无法说明/并不表示`）；相对差值跳过；考生分数不计入院校数字归因；新增 `YEAR_SCOPE_MISMATCH` 门，并以“范围安全拒答”替代会再次泄漏别的年份的回退模板。
- **修复前后证据**: 修复前 wrong-pass 1.0（`evidence_gate_abc_…114529Z`，保留）；修复后 2026-12-07 最终定标（干净 SHA `d0528b8`）：默认产品配置 22/22；模型路径 22/22、首次通过 16/18；干净轮 Evidence Gate A/B/C 18/18、0 泄漏、0 误杀（无错误候选，wrong-pass 记为 N/A 而非 0 成功率）。**G04.4 勘误**：历史 pre-final dirty 轮（base `9941b73`、tree `8c406c6`、`git_dirty=true`，不属于干净 `d0528b8` 定标）并非“抓到真实错误结论”；正确读法是错误结论 0、正确回答被误杀 **1/17（`ADV-POL-16`）**、wrong-pass N/A，“回退挽救 1/1”实为“误杀后回退救回本应正确的答案”。修复后同一草稿 0 issue；离线探针从 15 条扩到 **32 条**（0 误杀、0 误放），新增 `不意味着/不能说明` 否定正例回归（`artifacts/g04_3_20261207/evidence_gate_probes.json`）。G04.3 另有 16 条真实候选实验：16/16 事实正确、误杀 0/16、wrong-pass N/A（无错误候选），与 32 条探针分开报告。
- **技术权衡**: 事实正确性与枚举完整性分开计分——漏列一所可报院校算“不完整”，不算“错误事实”；门禁的职责是阻止错误事实。
- **遗留限制**: Gold 为 AI 辅助、客观规则重算、业主授权，`independence=false`，不是独立第三方盲审；样本仅 22 条；结论矛盾检查是有限的、以证据为锚的规则集，不是通用语义蕴含；更开放的结论仍需 Judge/HITL，本次作为已测限制而非已解决。
- **面试口述**: “我先承认门禁在对抗集上表现不行，再逐个定位：最典型的是 `ADV-POL-16`——模型其实答对了（‘平行不意味着顺序不重要’），是门禁和评分器的否定词表漏了‘不意味着’，把正确草稿误杀了。修完否定感知后同一草稿 0 issue；另外还修了相对差值被当分数、考生分数贴到院校、年份越界没拦。32 条离线探针 0 误杀 0 误放；16 条真实候选全部正确、误杀 0/16，但它没有错误候选，所以我没有拿它冒充错误拦截率。”
- **可能追问**: 22 条够不够？Gold 谁审的？为什么 16 条候选不能证明错误拦截？否定词表是通用语义蕴含吗？

---

## Case 15 — 动态 Agent 在受控研究范围没有准确率收益

- **业务背景**: 验证“Deep Agents 动态研究”是否比固定 Workflow 更好，而不是只保留历史结论。
- **故障现象**: 6 个新范围（3 完整、2 `partial_missing_year`、1 无数据）经真实 Deep Agents + Sandbox + 宿主 Oracle：固定 Workflow 契约 6/6，Deep Agents 首次 5/6（2021–2025 范围 `DYN-05` 以 `unverified_research` 失败），事实哈希 4/4；同一配对轮中固定臂 0 次模型调用 / 0.0159s（单任务均值），Deep Agents 30 次调用 / 135,549 tokens / 29.36s（单任务均值）。**后续定位**：`DYN-05` 的真实原因是第 4 次模型调用遇到 `OpenAIConnectionError`，该异常未被重试分类覆盖，任务被上层记为 `unverified_research`；不是稀疏数据本身。修复重试后干净轮 6/6（6 范围整组 36 calls / 164,052+7,097 tokens / 141.8s 总耗时 / 5 sandbox / 0 transport）——整组总耗时与上面的单任务均值不可直接相减。
- **发现方式**: 新 scopes 文件 + 正式入口真实执行 + 配对脚本 `research_workflow_vs_deepagents.py`。
- **根因定位**: ①受控 Harness 的审批范围被刻意限制为两个维度（admission-history / enrollment-plans）+ 固定 SQL + 沙箱描述性分析，这是正确性与治理的设计边界；②`DYN-05` 的失败不是动态 Agent 的准确率问题，而是 `OpenAIConnectionError` 未进入重试集合的传输恢复缺口。
- **源码/证据**: `benchmarks/research_eval_synthetic_12.py`、`benchmarks/research_workflow_vs_deepagents.py`、`benchmarks/research_dynamic_scopes_20261206.json`；`artifacts/research_eval_20261206/research_eval_20261206T122931Z.json`、`…T122954Z.json`。
- **处置**: 不伪造正向收益，也不删实验。**记录有限结论并收缩适用范围**：动态 Agent 的价值限定为真实沙箱执行、覆盖缺口/无数据/失败契约处理和传输重试恢复；在结构化研究范围上没有准确率优势，且成本/延迟显著更高。修复重试后契约 6/6，因此不再把 `DYN-05` 表述为“稀疏数据击败 Agent”。
- **技术权衡**: 收缩宣称会弱化“Agent 很强”的叙事，但保留了可验证的工程价值（沙箱、审批、Oracle、恢复契约）。
- **遗留限制**: 未构造出公平且可复现的“动态 Agent 必然更优”任务；工具失败恢复目前只有单次沙箱重试语义，缺少多工具故障注入。
- **面试口述**: “我专门为动态 Agent 新造了 6 个范围，结果它和固定 Workflow 契约、事实都一样，但贵了几十倍。所以我不说它更准，只说它在该范围的价值是沙箱执行和失败/覆盖契约；真正的自适应多源任务不在当前受控范围内。”
- **可能追问**: 那为什么还要 Deep Agents？什么时候它才值得？失败恢复测到了吗？


---

## Case 16 — “能上哪些大学”只查了稳档，枚举不完整

- **业务背景**: 用户问“515 分能上哪些大学”，产品应给出该省份/科类/年份下所有可报院校，而不是只给一所。
- **故障现象**: 困难集 7 条枚举型事实用例中，模型路径只返回 1 所院校；`eligible_fact_coverage` 失败。
- **发现方式**: 冻结 22 条困难集 + 真实模型路径复测；对比结构化 evidence 与 Gold 的 eligible 集合。
- **根因定位**: `data_query_node` 只调用 `query_match_schools_v2(strategy="稳")`，返回位次 ±5–10% 的“稳”档核心；问“哪些”时天然不完整。另有 2024 请求被 `YEAR_SCOPE_MISMATCH` 误拒，尽管 2024 数据存在。
- **源码**: `server/graph/nodes/data_nodes.py`、`legacy/gaokao_data.py`、`server/services/data_query.py`。
- **修复方案**: 新增 `query_eligible_schools`，按省份/科类/年份精确 scope 枚举“最低分 ≤ 用户分且不低于用户分-90”的院校；数据查询改为年份感知；未知年份/未知院校/多年度对比走显式边界拒答。
- **修复前后证据**: 默认产品配置从 12/22 提升到 22/22；模型路径从 12/22 提升到 22/22（首次通过 16/18）；`eligible_fact_coverage` 1.0。
- **技术权衡**: 枚举型回答会变长；用 90 分带宽和最多 15 所限制控制长度，同时保持“可报”语义。
- **遗留限制**: 合成数据只有 8 所院校；真实数据需要分页/去重和更细的专业组口径。
- **面试口述**: “根因不是模型不会答，而是数据层只查了稳档。我把‘哪些’改成按 scope 枚举可报院校，并让年份真正进入查询；默认配置 22/22，模型路径也到 22/22。”
- **可能追问**: 为什么不直接查全部？90 分带宽怎么定？专业组怎么处理？

---

## Case 17 — 边界/追问错误：2026 分数与非存在院校被反问省份

- **业务背景**: 用户问不支持的 2026 分数或数据中不存在的院校，系统应明确说“无法验证”，而不是继续收集省份/分数槽位。
- **故障现象**: `ADV-FAB-18/19` 被路由为 `CLARIFY`，回复“请问您是哪个省”，既没有回答，也没有说明年份/实体不可验证。
- **发现方式**: 困难集对抗用例 + 真实模型路径回执。
- **根因定位**: ①`profile_check` 只按缺失槽位追问，不知道“不支持年份/未知院校”是安全边界；②SoulQuery 使用持久化 profile，未合并本轮新提取的槽位，可能反问用户刚给过的信息。
- **源码**: `server/graph/nodes/boundary.py`、`server/graph/nodes/check.py`、`server/graph/nodes/question.py`、`server/routes/chat.py`。
- **修复方案**: 新增确定性 boundary：不支持年份、多年度对比、未知院校返回显式不足；`knowledge_query` 直接跳过实体边界；澄清前合并本轮槽位，且只问真正缺失的字段。
- **修复前后证据**: `ADV-FAB-18/19` 从失败变为成功；`explicit_insufficient` 1.0；默认配置与模型路径均为 22/22。
- **技术权衡**: 边界规则故意偏窄，数据库不可读时 fail-open；避免把“哪些大学”这类泛称误判为未知院校。
- **遗留限制**: 真实院校名/别名覆盖仍依赖数据库；更复杂的多实体比较需要结构化研究入口。
- **面试口述**: “这类问题不该继续追问，而该明确说数据不支持。我把年份/实体边界做成确定性节点，并修了澄清时用旧 profile 反问的 bug。”
- **可能追问**: 怎么避免把“师范大学”误判成未知院校？真实院校别名怎么办？多年度对比为什么拒绝？
