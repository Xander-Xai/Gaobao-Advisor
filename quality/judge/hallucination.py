"""hallucination — 幻觉检测器。

基于规则的幻觉检测，识别 AI 回答中可能编造的数字、实体和缺失的来源引用。
"""

from __future__ import annotations

import re


class HallucinationDetector:
    """幻觉检测器 — 检测 AI 回答中的潜在幻觉。"""

    # ── 数字+单位模式 ────────────────────────────────────────────────
    _NUMERIC_PATTERNS: list[re.Pattern[str]] = [
        re.compile(r"(\d+\.?\d*)\s*分"),  # 分数: 680分, 92.5分
        re.compile(r"(\d+\.?\d*)\s*元"),  # 金额: 5000元
        re.compile(r"(\d+\.?\d*)\s*%"),  # 百分比: 95%
        re.compile(r"(\d+\.?\d*)\s*万人?"),  # 人数: 10万
        re.compile(r"(\d+\.?\d*)\s*个"),  # 数量: 3个
        re.compile(r"(\d{4})\s*年"),  # 年份: 2024年
        re.compile(r"(\d+\.?\d*)\s*倍"),  # 倍数: 3倍
        re.compile(r"(\d+\.?\d*)\s*名"),  # 排名: 第5名
        re.compile(r"(\d+\.?\d*)\s*所"),  # 学校数: 10所
        re.compile(r"(\d+\.?\d*)\s*条"),  # 条数: 5条
    ]

    # ── 学校名称模式 ────────────────────────────────────────────────
    # Require an explicit school suffix. A bare category token (e.g. "理工",
    # "师范") matched ordinary prose such as "覆盖多数理工和医药类" and then
    # treated that phrase as a fabricated school, rejecting valid answers.
    _SCHOOL_PATTERNS: list[re.Pattern[str]] = [
        re.compile(r"([一-鿿]{2,6}大学)"),
        re.compile(r"([一-鿿]{2,6}学院)"),
        re.compile(r"([一-鿿]{2,4}(?:师范|理工|医科|财经|政法|工业|农业)(?:大学|学院))"),
    ]

    # ── 学校名中不应出现的动词/修饰词/连词 ─────────────────────────
    _SCHOOL_VERB_PREFIXES: tuple[str, ...] = (
        "推荐",
        "考虑",
        "选择",
        "可以",
        "应该",
        "还是",
        "或者",
        "如果",
        "但是",
        "虽然",
        "不过",
        "建议",
        "报考",
        "填报",
        "关注",
        "了解",
        "看看",
        "比较",
        "优先",
        "避免",
        "和",
        "与",
        "及",
        "、",
        "，",
        "。",
    )

    # ── 专业名称模式 ────────────────────────────────────────────────
    # Only strong, unambiguous major suffixes are treated as entities. A broad
    # ``…专业`` pattern matched ordinary prose ("具体专业", "可报专业",
    # "先按专业") and rejected otherwise-correct SQL/policy answers; a missed
    # fabricated bare major is far cheaper than discarding a valid answer.
    _MAJOR_PATTERNS: list[re.Pattern[str]] = [
        re.compile(
            r"(?<![一-鿿])([一-鿿]{2,6}(?:科学与技术|工程|医学|法学|经济学|管理学|"
            r"文学|数学|物理学|化学|历史学|哲学|教育学|心理学|统计学|会计学|金融学|"
            r"建筑学|艺术学|自动化))"
        ),
    ]

    # ── 通用措辞片段（不是具体专业名，不应触发实体幻觉） ─────────────
    # The major pattern is intentionally broad, so prose such as "创新或管理"
    # or "如部分新兴技术" is captured as a fake major. Those phrases are
    # methodology wording, not entities, and flagging them discards otherwise
    # correct answers. Reject captures that contain these generic fragments.
    _MAJOR_GENERIC_FRAGMENTS: tuple[str, ...] = (
        "或",
        "如",
        "例如",
        "比如",
        "部分",
        "新兴",
        "跨领域",
        "这种",
        "各类",
        "相关",
        "其他",
        "整体",
        "综合",
        "长期",
        "短期",
        "基础",
        "职业",
        "岗位",
        "领域",
        "行业",
        "能力",
        "方向",
        # Function words / verbs that prose surrounds a noun with. A real
        # major name rarely contains them, and a false negative here is far
        # cheaper than discarding a correct answer.
        "的",
        "和",
        "与",
        "及",
        "等",
        "以",
        "需",
        "应",
        "该",
        "要",
        "关注",
        "建议",
        "考虑",
        "选择",
        "实际",
        "决策",
        "进行",
        "提供",
        "说明",
        "分析",
        "结合",
        "通过",
        "适合",
        "是否",
        "可以",
        "根据",
        "基于",
        "用于",
        "作为",
        "帮助",
        "支持",
        "提升",
        "了解",
        "擅长",
        "若",
        "更",
        "偏好",
        "评估",
        "判断",
        "确认",
        "使用",
        "采用",
        "优先",
        "避免",
        "重视",
        "培养",
        # Conjunctions/verbs/adjectives that the broad major regex can glue to
        # a following noun. They are prose, not part of a real major name.
        "而",
        "对比",
        "权威",
        "访问",
        "请",
        "即可",
        "以及",
        "相对",
        "相对而言",
        # Quantifier / summary prose that the broad "…专业" alternative glues
        # together, e.g. "覆盖较多理工类专业" is a sentence fragment, not a
        # major entity.
        "覆盖",
        "包括",
        "涉及",
        "较多",
        "多数",
        "主要",
        "常见",
        "通常",
        "一般",
        "门类",
        "类",
    )

    # ── 来源引用模式 ────────────────────────────────────────────────
    _SOURCE_PATTERNS: list[re.Pattern[str]] = [
        re.compile(r"数据显示[，,]?\s*"),
        re.compile(r"据统计[，,]?\s*"),
        re.compile(r"根据统计[，,]?\s*"),
        re.compile(r"研究表明[，,]?\s*"),
        re.compile(r"调查发现[，,]?\s*"),
        re.compile(r"有关报告[，,]?\s*"),
        re.compile(r"权威数据显示[，,]?\s*"),
        # "非官方数据" is the opposite of an official attribution, so it must
        # not be read as the "官方数据" claim pattern.
        re.compile(r"(?<!非)官方数据[，,]?\s*"),
    ]

    # ── 来源引用后续模式（有来源的标志） ─────────────────────────────
    _ATTRIBUTION_PATTERNS: list[re.Pattern[str]] = [
        re.compile(r"来源[：:]\s*\S+"),
        re.compile(r"据《[^》]+》"),
        re.compile(r"根据[《<][^》>]+[》>]"),
        re.compile(r"教育部(?:公告|通知|文件)"),
        re.compile(r"阳光高考"),
        re.compile(r"各省(?:招生|考试)(?:院|中心|办)"),
        re.compile(r"中国教育在线"),
    ]

    # ── 矛盾指示词对（肯定 vs 否定） ────────────────────────────
    _CONTRADICTION_PAIRS: list[tuple[re.Pattern[str], re.Pattern[str]]] = [
        (
            re.compile(r"(\S+)\s*(?:很|非常|特别|挺)?(?:好|不错|优秀|推荐)"),
            re.compile(r"(\S+)\s*(?:很|非常|特别|挺)?(?:不好|不行|差|糟糕|不推荐|别|不要)"),
        ),
        (
            re.compile(r"(\S+)\s*(?:值得|应该|可以|建议)(?:考虑|选择|报考)"),
            re.compile(r"(\S+)\s*(?:不值得|不应该|不可以|不建议|别|不要)(?:考虑|选择|报考)"),
        ),
        (re.compile(r"(\S+)\s*(?:有|是有)(?:前途|前景|希望)"), re.compile(r"(\S+)\s*(?:没有|没|无)(?:前途|前景|希望)")),
    ]

    def detect(
        self,
        reply: str,
        query: str = "",
        knowledge_chunks: str | None = None,
        conversation_history: list[str] | None = None,
    ) -> list[str]:
        """检测 AI 回答中的潜在幻觉。

        Args:
            reply: AI 生成的回答。
            query: 用户原始问题（暂未使用，预留扩展）。
            knowledge_chunks: 知识库参考文本。
            conversation_history: 前几轮对话文本列表，用于矛盾检测。

        Returns:
            幻觉标记列表，如 ["numeric:680", "entity_school:某某大学", "source_missing"]。
        """
        if not reply or not reply.strip():
            return []

        flags: list[str] = []
        knowledge_text = knowledge_chunks or ""
        if isinstance(knowledge_text, (list, tuple)):
            knowledge_text = "\n".join(str(item) for item in knowledge_text)

        # 1. 数字幻觉检测
        flags.extend(self._detect_numeric_hallucination(reply, knowledge_text))

        # 2. 实体幻觉检测
        flags.extend(self._detect_entity_hallucination(reply, knowledge_text))

        # 3. 来源引用缺失检测
        flags.extend(self._detect_source_attribution_missing(reply))

        # 4. 矛盾检测
        flags.extend(self._detect_contradiction(reply, conversation_history))

        return flags

    def _detect_numeric_hallucination(self, reply: str, knowledge_text: str) -> list[str]:
        """检测数字幻觉 — 回复中的数字是否出现在知识库中。"""
        flags: list[str] = []

        for pattern in self._NUMERIC_PATTERNS:
            for match in pattern.finditer(reply):
                full_match = match.group(0)
                number = match.group(1)

                # 年份通常不需要验证
                if "年" in full_match and re.match(r"^\d{4}$", number):
                    continue

                # 检查数字是否出现在知识库中
                if knowledge_text and number not in knowledge_text:
                    # 提取完整匹配中的数字+单位作为标记
                    flag_value = re.sub(r"\s+", "", full_match)
                    flags.append(f"numeric:{flag_value}")

        return flags

    def _detect_entity_hallucination(self, reply: str, knowledge_text: str) -> list[str]:
        """检测实体幻觉 — 学校/专业名称是否出现在知识库中。"""
        flags: list[str] = []

        # 学校名称检测
        seen_schools: set[str] = set()
        for pattern in self._SCHOOL_PATTERNS:
            for match in pattern.finditer(reply):
                school = self._strip_verb_prefix(match.group(1))
                if not school or school in seen_schools:
                    continue
                seen_schools.add(school)

                # 常见学校白名单（无需验证）
                if self._is_common_school(school):
                    continue

                if knowledge_text:
                    if school not in knowledge_text:
                        flags.append(f"entity_school:{school}")
                else:
                    # No knowledge base to validate against — flag as unverified
                    flags.append(f"entity_school_unverified:{school}")

        # 专业名称检测
        seen_majors: set[str] = set()
        for pattern in self._MAJOR_PATTERNS:
            for match in pattern.finditer(reply):
                major = self._strip_verb_prefix(match.group(1))
                if not major or major in seen_majors:
                    continue
                seen_majors.add(major)

                # 过滤过短的匹配（可能是误匹配）
                if len(major) < 3:
                    continue

                # 过滤通用措辞片段（不是具体专业名）
                if any(fragment in major for fragment in self._MAJOR_GENERIC_FRAGMENTS):
                    continue

                if knowledge_text:
                    if major not in knowledge_text:
                        flags.append(f"entity_major:{major}")
                else:
                    # No knowledge base to validate against — flag as unverified
                    flags.append(f"entity_major_unverified:{major}")

        return flags

    def _detect_source_attribution_missing(self, reply: str) -> list[str]:
        """检测来源引用缺失 — 使用了"数据显示"等表述但未给出具体来源。"""
        flags: list[str] = []

        for pattern in self._SOURCE_PATTERNS:
            for match in pattern.finditer(reply):
                start = match.end()
                # 检查后续 50 个字符内是否有来源引用
                after_text = reply[start : start + 50]

                has_attribution = any(attr.search(after_text) for attr in self._ATTRIBUTION_PATTERNS)

                if not has_attribution:
                    flags.append("source_missing")
                    return flags  # 只需标记一次

        return flags

    def _detect_contradiction(self, reply: str, conversation_history: list[str] | None = None) -> list[str]:
        """检测矛盾 — 回复与对话历史中的表述是否自相矛盾。

        Args:
            reply: 当前 AI 回答。
            conversation_history: 前几轮对话文本列表。

        Returns:
            矛盾标记列表，如 ["contradiction:计算机"]。
        """
        if not conversation_history:
            return []

        flags: list[str] = []
        history_text = " ".join(conversation_history)

        for pos_pattern, neg_pattern in self._CONTRADICTION_PAIRS:
            # Find affirmative mentions in reply
            pos_matches = list(pos_pattern.finditer(reply))
            if not pos_matches:
                continue
            # Find negative mentions in history (or vice versa)
            neg_matches = list(neg_pattern.finditer(history_text))

            # Also check the reverse: negative in reply, affirmative in history
            neg_in_reply = list(neg_pattern.finditer(reply))
            pos_in_history = list(pos_pattern.finditer(history_text))

            # Collect topics that appear with opposite sentiment
            contradiction_topics: set[str] = set()
            for pm in pos_matches:
                topic = pm.group(1).strip()
                if len(topic) >= 2 and not topic.startswith(("这", "那", "其", "很")):
                    for nm in neg_matches:
                        if nm.group(1).strip() == topic:
                            contradiction_topics.add(topic)

            for nm in neg_in_reply:
                topic = nm.group(1).strip()
                if len(topic) >= 2 and not topic.startswith(("这", "那", "其", "很")):
                    for pm in pos_in_history:
                        if pm.group(1).strip() == topic:
                            contradiction_topics.add(topic)

            for topic in contradiction_topics:
                flags.append(f"contradiction:{topic}")

        return flags

    @staticmethod
    def _strip_verb_prefix(name: str) -> str:
        """去除匹配到的实体名中的动词前缀。

        正则可能匹配到"推荐考虑浙江大学"，需要迭代去除前缀直到提取"浙江大学"。
        """
        changed = True
        while changed:
            changed = False
            for prefix in HallucinationDetector._SCHOOL_VERB_PREFIXES:
                if name.startswith(prefix):
                    name = name[len(prefix) :]
                    changed = True
                    break  # 重新检查，前缀可能重叠
        return name

    @staticmethod
    def _is_common_school(name: str) -> bool:
        """判断是否为常见知名学校（白名单，无需验证）。"""
        common = {
            "清华大学",
            "北京大学",
            "复旦大学",
            "上海交通大学",
            "浙江大学",
            "南京大学",
            "中国科学技术大学",
            "武汉大学",
            "华中科技大学",
            "中山大学",
            "四川大学",
            "山东大学",
            "同济大学",
            "东南大学",
            "天津大学",
            "南开大学",
            "厦门大学",
            "吉林大学",
            "中南大学",
            "湖南大学",
            "重庆大学",
            "兰州大学",
            "中国人民大学",
            "北京师范大学",
            "华东师范大学",
            "北京航空航天大学",
            "北京理工大学",
            "哈尔滨工业大学",
            "西安交通大学",
            "西北工业大学",
            "大连理工大学",
            "华南理工大学",
            "电子科技大学",
            "中国农业大学",
            "中国海洋大学",
            "中央民族大学",
            "国防科技大学",
            "东北大学",
            "郑州大学",
        }
        return name in common
