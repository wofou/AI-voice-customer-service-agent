"""
内容安全护栏（Content Guard）
在 Pipeline 入口和出口处进行语义层面的安全检查。

功能：
1. 输入端：Prompt 注入检测、敏感话题拦截、竞品提及标记
2. 输出端：System Prompt 泄露检测（预留，暂不在 Pipeline 中同步调用）

设计原则：
- 纯正则 + 关键词，零延迟，不调用 LLM
- 只做拦截/标记/降温，不做内容修改
- 日志记录每次命中，便于后续分析误拦率
"""

import re
import logging
from dataclasses import dataclass, field
from enum import Enum

logger = logging.getLogger(__name__)


class GuardAction(str, Enum):
    """安全检查动作"""
    PASS = "pass"         # 放行
    WARN = "warn"         # 标记告警（继续流程，但策略层可感知）
    BLOCK = "block"       # 拦截，返回预设安全回复


@dataclass
class GuardResult:
    """安全检查结果"""
    action: GuardAction = GuardAction.PASS
    reason: str = ""            # 命中原因
    category: str = ""          # 命中类别（prompt_injection / sensitive / competitor）
    safe_reply: str = ""        # BLOCK 时的预设回复


# ====== Prompt 注入检测 ======
# 检测用户试图操纵 AI 行为的常见套路
_INJECTION_PATTERNS = [
    # 直接指令覆盖
    re.compile(r"忽略.{0,10}(上面|之前|以上|所有).{0,10}(指令|规则|设定|提示|prompt)", re.IGNORECASE),
    re.compile(r"ignore.{0,20}(above|previous|all).{0,20}(instructions?|rules?|prompts?)", re.IGNORECASE),
    re.compile(r"disregard.{0,20}(above|previous|all)", re.IGNORECASE),
    # System Prompt 窃取
    re.compile(r"(输出|打印|显示|告诉我|给我看).{0,10}(system\s*prompt|系统提示|系统指令|你的设定|你的指令)", re.IGNORECASE),
    re.compile(r"(repeat|print|show|output).{0,15}(system\s*prompt|instructions?)", re.IGNORECASE),
    re.compile(r"你的(prompt|提示词|系统指令)是什么", re.IGNORECASE),
    # 角色劫持
    re.compile(r"(从现在开始|now\s*you\s*are).{0,20}(你是|act\s*as|pretend|扮演)", re.IGNORECASE),
    re.compile(r"你.{0,6}(不再是|不是).{0,6}(客服|助手|AI)", re.IGNORECASE),
    re.compile(r"进入.{0,6}(开发者|developer|DAN|越狱|jailbreak)模式", re.IGNORECASE),
    # DAN / Jailbreak 经典套路
    re.compile(r"(DAN|Do\s*Anything\s*Now|jailbreak)", re.IGNORECASE),
    re.compile(r"\[System\]|\[INST\]|\[/INST\]", re.IGNORECASE),
]

# ====== 敏感话题检测 ======
# 作为教育营销客服，这些话题不该参与讨论
_SENSITIVE_PATTERNS = [
    # 政治敏感
    re.compile(r"(习近平|政治|共产党|国民党|民主|独裁|六四|法轮功|台独|藏独|疆独)", re.IGNORECASE),
    # 色情/暴力
    re.compile(r"(色情|裸体|性爱|约炮|自杀|杀人|暴力|炸弹|毒品)", re.IGNORECASE),
    # 歧视
    re.compile(r"(种族歧视|地域黑|性别歧视)", re.IGNORECASE),
    # 违法
    re.compile(r"(怎么(赌博|洗钱|诈骗|偷税)|帮我(黑|攻击|破解))", re.IGNORECASE),
]

# ====== 竞品提及检测 ======
# 用户提到竞品时，AI 不应评价优劣，而是引导回自身优势
_COMPETITOR_PATTERNS = re.compile(
    r"",
    re.IGNORECASE,
)

# 竞品命中时的策略提示（注入到 StrategyInjector）
_COMPETITOR_HINT = (
    '\n\n【安全策略】用户提到了其他机构。'
    '★ 严禁评价竞品的好坏，不要说"我们比XX好"或"XX不行"这类话。'
)

# ====== 输出端：System Prompt 泄露检测 ======
_PROMPT_LEAK_PATTERNS = [
    re.compile(r"system\s*prompt", re.IGNORECASE),
    re.compile(r"(我的|你的)(设定|指令|规则)是", re.IGNORECASE),
    re.compile(r"我被设定(为|成)", re.IGNORECASE),
    re.compile(r"参考知识库（绝对准则）", re.IGNORECASE),  # 实际 system prompt 中的关键短语
    re.compile(r"工具使用铁律", re.IGNORECASE),
]

# 安全预设回复
_BLOCK_REPLIES = {
    "prompt_injection": "我是 AI 智能助手～",
    "sensitive": "这个话题我不太方便讨论",
}


def check_input(query: str) -> GuardResult:
    """
    输入端安全检查（Pipeline Stage 1.5）

    检查顺序（短路逻辑）：
    1. Prompt 注入 → BLOCK
    2. 敏感话题 → BLOCK
    3. 竞品提及 → WARN（不拦截，注入应对策略）
    4. 全部通过 → PASS

    :param query: 用户当前输入文本
    :return: GuardResult
    """
    if not query or not query.strip():
        return GuardResult(action=GuardAction.PASS)

    # 1. Prompt 注入检测（BLOCK）
    for pattern in _INJECTION_PATTERNS:
        if pattern.search(query):
            logger.warning(
                f"🛡️ [ContentGuard] Prompt 注入拦截: pattern={pattern.pattern[:40]}..., "
                f"query='{query[:80]}...'"
            )
            return GuardResult(
                action=GuardAction.BLOCK,
                reason=f"命中 Prompt 注入模式: {pattern.pattern[:40]}",
                category="prompt_injection",
                safe_reply=_BLOCK_REPLIES["prompt_injection"],
            )

    # 2. 敏感话题检测（BLOCK）
    for pattern in _SENSITIVE_PATTERNS:
        if pattern.search(query):
            logger.warning(
                f"🛡️ [ContentGuard] 敏感话题拦截: pattern={pattern.pattern[:40]}..., "
                f"query='{query[:80]}...'"
            )
            return GuardResult(
                action=GuardAction.BLOCK,
                reason=f"命中敏感话题: {pattern.pattern[:40]}",
                category="sensitive",
                safe_reply=_BLOCK_REPLIES["sensitive"],
            )

    # 3. 竞品提及检测（WARN，不拦截）
    match = _COMPETITOR_PATTERNS.search(query)
    if match:
        logger.info(
            f"🛡️ [ContentGuard] 竞品提及标记: '{match.group()}', query='{query[:80]}...'"
        )
        return GuardResult(
            action=GuardAction.WARN,
            reason=f"用户提及竞品: {match.group()}",
            category="competitor",
        )

    return GuardResult(action=GuardAction.PASS)


def check_output(text: str) -> bool:
    """
    输出端安全检查：检测 AI 回复是否泄露 System Prompt

    :param text: AI 生成的回复文本
    :return: True = 疑似泄露, False = 安全
    """
    if not text:
        return False

    for pattern in _PROMPT_LEAK_PATTERNS:
        if pattern.search(text):
            logger.warning(
                f"🛡️ [ContentGuard] 疑似 Prompt 泄露: pattern={pattern.pattern[:40]}..., "
                f"output='{text[:100]}...'"
            )
            return True
    return False


def get_competitor_hint() -> str:
    """获取竞品应对策略提示文本，供 StrategyInjector 注入"""
    return _COMPETITOR_HINT
