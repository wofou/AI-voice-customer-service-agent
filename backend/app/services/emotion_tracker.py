"""
实时情绪感知引擎
纯规则方案，零延迟，不额外调用 LLM。

从最近的用户消息中检测情绪信号：
  - 重复提问（编辑距离相似度 > 0.8）
  - 放弃/不满（"算了"、"不用了"、"什么破AI"等）
  - 焦虑/急切（"急"、"马上"、"赶紧"等）
  - 积极/肯定（"太好了"、"就这样吧"等确认成交信号）

检测结果注入到 StrategyInjector 中，引导 LLM 做出情绪适配的回答。
"""

import re
import logging
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

# ====== 情绪类型 ======
EMOTION_NEUTRAL = "neutral"
EMOTION_FRUSTRATED = "frustrated"      # 重复提问未得到满意回答
EMOTION_ABANDONED = "abandoned"        # 放弃/不想继续
EMOTION_ANXIOUS = "anxious"            # 焦虑/急切
EMOTION_NEGATIVE = "negative"          # 不满/生气
EMOTION_POSITIVE = "positive"          # 积极/肯定


@dataclass
class EmotionState:
    """情绪检测结果"""
    emotion_type: str = EMOTION_NEUTRAL
    intensity: float = 0.0              # 0.0 ~ 1.0
    repeated_count: int = 0             # 重复提问次数
    trigger_handoff: bool = False       # 是否应触发人工转接
    strategy_hint: str = ""             # 注入到 enriched_rag 的策略文本


# ====== 情绪信号正则 ======
_ABANDON_PATTERNS = re.compile(
    r"(算了|不用了|没关系|别说了|不想听|不管了|无所谓|随便吧|不聊了|不问了|拉倒|得了)",
    re.IGNORECASE,
)

_NEGATIVE_PATTERNS = re.compile(
    r"(烦死了|什么破|垃圾|废物|没用|傻|蠢|笨|有病|神经|投诉|差评|骗人|骗子|"
    r"搞什么|什么玩意|不靠谱|坑人|坑|恶心|讨厌|滚|闭嘴)",
    re.IGNORECASE,
)

_ANXIOUS_PATTERNS = re.compile(
    r"(急|赶紧|马上|快点|立刻|来不及|着急|催|等不了|抓紧|十万火急|怎么还没|太慢)",
    re.IGNORECASE,
)

_POSITIVE_PATTERNS = re.compile(
    r"(太好了|太棒了|就这样|就这个|可以|行|好的.*报名|想报名|怎么报|在哪报|联系方式|"
    r"加微信|加个微信|留个电话|预约|定了|成交|下单)",
    re.IGNORECASE,
)


# ====== 情绪策略文本 ======
_EMOTION_STRATEGIES: dict[str, str] = {
    EMOTION_FRUSTRATED: (
        '\n\n【情绪感知：用户重复提问】'
        
    ),
    EMOTION_ABANDONED: (
        '\n\n【情绪感知：用户想放弃】'
        
    ),
    EMOTION_NEGATIVE: (
        '\n\n【情绪感知：用户不满】'
        
    ),
    EMOTION_ANXIOUS: (
        '\n\n【情绪感知：用户着急】'
        
    ),
    EMOTION_POSITIVE: (
        '\n\n【情绪感知：用户积极/有成交意愿】'
        
    ),
}


def _edit_distance_ratio(s1: str, s2: str) -> float:
    """
    计算两个字符串的编辑距离相似度（0~1，1 表示完全相同）。
    使用简化版 Levenshtein 距离，适用于短文本（< 200 字）。
    """
    if not s1 or not s2:
        return 0.0
    if s1 == s2:
        return 1.0

    # 超长文本只比较前 200 字
    s1 = s1[:200]
    s2 = s2[:200]

    len1, len2 = len(s1), len(s2)
    # 长度差异过大，直接判不相似
    if abs(len1 - len2) / max(len1, len2) > 0.5:
        return 0.0

    # 简化版 DP（空间优化到 O(min(m,n))）
    if len1 < len2:
        s1, s2 = s2, s1
        len1, len2 = len2, len1

    prev = list(range(len2 + 1))
    for i in range(1, len1 + 1):
        curr = [i]
        for j in range(1, len2 + 1):
            cost = 0 if s1[i - 1] == s2[j - 1] else 1
            curr.append(min(curr[j - 1] + 1, prev[j] + 1, prev[j - 1] + cost))
        prev = curr

    distance = prev[len2]
    max_len = max(len1, len2)
    return 1.0 - (distance / max_len) if max_len > 0 else 1.0


class EmotionTracker:
    """
    实时情绪追踪器。

    从消息列表中提取最近 N 条用户消息，检测情绪信号。
    纯规则引擎，零 LLM 调用、零延迟。

    优先级：negative > frustrated > abandoned > anxious > positive > neutral
    """

    # 重复检测的相似度阈值
    SIMILARITY_THRESHOLD = 0.7
    # 扫描的最近用户消息条数
    SCAN_WINDOW = 5
    # 触发自动转接的重复次数
    HANDOFF_REPEAT_THRESHOLD = 3

    @staticmethod
    def detect(messages: list[dict]) -> EmotionState:
        """
        扫描最近用户消息，输出情绪状态。

        :param messages: 完整消息列表 [{"role": "user", "content": "..."}, ...]
        :return: EmotionState 检测结果
        """
        # 提取最近 N 条用户消息
        user_messages = []
        for msg in reversed(messages):
            if msg.get("role") == "user":
                content = msg.get("content", "")
                if isinstance(content, str) and content.strip():
                    user_messages.append(content.strip())
            if len(user_messages) >= EmotionTracker.SCAN_WINDOW:
                break
        user_messages.reverse()  # 恢复时间顺序

        if not user_messages:
            return EmotionState()

        latest = user_messages[-1]

        # ---- 1. 负面情绪检测（最高优先级） ----
        if _NEGATIVE_PATTERNS.search(latest):
            return EmotionState(
                emotion_type=EMOTION_NEGATIVE,
                intensity=0.9,
                trigger_handoff=True,  # 负面情绪直接建议转人工
                strategy_hint=_EMOTION_STRATEGIES[EMOTION_NEGATIVE],
            )

        # ---- 2. 重复提问检测 ----
        repeated_count = 0
        if len(user_messages) >= 2:
            for prev in user_messages[:-1]:
                sim = _edit_distance_ratio(latest, prev)
                if sim >= EmotionTracker.SIMILARITY_THRESHOLD:
                    repeated_count += 1

        if repeated_count >= 1:
            trigger = repeated_count >= (EmotionTracker.HANDOFF_REPEAT_THRESHOLD - 1)
            intensity = min(0.5 + repeated_count * 0.2, 1.0)
            hint = _EMOTION_STRATEGIES[EMOTION_FRUSTRATED]
            if trigger:
                hint += (
                    '\n★ 用户已重复问了相同的问题多次，强烈建议调用 transfer_to_human 转接人工。'
                )
            return EmotionState(
                emotion_type=EMOTION_FRUSTRATED,
                intensity=intensity,
                repeated_count=repeated_count,
                trigger_handoff=trigger,
                strategy_hint=hint,
            )

        # ---- 3. 放弃/不想继续 ----
        if _ABANDON_PATTERNS.search(latest):
            return EmotionState(
                emotion_type=EMOTION_ABANDONED,
                intensity=0.7,
                strategy_hint=_EMOTION_STRATEGIES[EMOTION_ABANDONED],
            )

        # ---- 4. 焦虑/急切 ----
        if _ANXIOUS_PATTERNS.search(latest):
            return EmotionState(
                emotion_type=EMOTION_ANXIOUS,
                intensity=0.6,
                strategy_hint=_EMOTION_STRATEGIES[EMOTION_ANXIOUS],
            )

        # ---- 5. 积极/成交信号 ----
        if _POSITIVE_PATTERNS.search(latest):
            return EmotionState(
                emotion_type=EMOTION_POSITIVE,
                intensity=0.8,
                strategy_hint=_EMOTION_STRATEGIES[EMOTION_POSITIVE],
            )

        return EmotionState()
