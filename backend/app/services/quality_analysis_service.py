"""
对话质量分析服务
聚合用户差评反馈 + 对话上下文，调用 LLM 生成诊断报告
"""

import json
import logging
from pathlib import Path
from datetime import datetime, timezone, timedelta
from typing import AsyncGenerator

from sqlalchemy import select

from volcenginesdkarkruntime import AsyncArk

from app.services.llm_client import get_ark_client, get_endpoint
from app.models.user import get_session
from app.models.chat import ChatSession, ChatMessage

logger = logging.getLogger(__name__)

# 反馈数据文件路径（与 feedback_service 一致）
FEEDBACK_FILE = Path(__file__).parent.parent.parent / "data" / "feedback.jsonl"

# ====== Evaluator Prompt 模板 ======
EVALUATOR_PROMPT = """你是一个顶级的 AI 产品经理和 Prompt 工程师。以下是用户点踩（不满）的对话负面案例（Bad Cases）：

{bad_cases_text}

请分析：
1. 【缺陷归类】：这些 Bad Case 的主要问题集中在哪几类？（如：幻觉编造、语气生硬、无法理解隐含意图、没有调用工具、回答过长/过短、知识过时等）。对每类给出典型示例。
2. 【根因分析】：对每类缺陷，分析可能的根因（Prompt 指令不足、上下文注入问题、模型能力限制等）。
3. 【Prompt 优化建议】：基于上述缺陷，为了让后续模型表现更好，目前的 System Prompt 应该重点补充哪些指令限制？请直接给出可复制的 Prompt 段落，格式清晰，可直接粘贴使用。
4. 【优先级排序】：按影响范围和严重程度，将建议按优先级排序。

请用 Markdown 格式输出报告。"""


class QualityAnalysisService:
    """对话质量分析服务（Bad Case 提取 + LLM 流式诊断）"""

    def __init__(self):
        """初始化 LLM 客户端（通过统一工厂获取）"""
        self.client = get_ark_client()
        if not self.client:
            logger.warning("[QualityAnalysis] LLM 客户端不可用，分析服务不可用")

    # ------------------------------------------------------------------
    # 1. Bad Case 提取
    # ------------------------------------------------------------------

    def _read_dislike_feedbacks(self, days: int = 7) -> list[dict]:
        """
        从 feedback.jsonl 中读取最近 N 天的 dislike 记录

        :param days: 回溯天数
        :return: 差评反馈列表
        """
        if not FEEDBACK_FILE.exists():
            logger.warning("[QualityAnalysis] feedback.jsonl 不存在，无差评数据")
            return []

        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        bad_feedbacks = []

        try:
            with open(FEEDBACK_FILE, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        record = json.loads(line)
                    except json.JSONDecodeError:
                        continue

                    # 只取 dislike
                    if record.get("feedback") != "dislike":
                        continue

                    # 时间过滤
                    ts_str = record.get("timestamp", "")
                    if ts_str:
                        try:
                            ts = datetime.fromisoformat(ts_str)
                            # 如果没有时区信息，假定为 UTC
                            if ts.tzinfo is None:
                                ts = ts.replace(tzinfo=timezone.utc)
                            if ts < cutoff:
                                continue
                        except (ValueError, TypeError):
                            pass  # 解析失败则不按时间过滤，保留该条

                    bad_feedbacks.append(record)

        except Exception as e:
            logger.error(f"[QualityAnalysis] 读取 feedback.jsonl 失败: {e}")

        logger.info(f"[QualityAnalysis] 近 {days} 天差评数: {len(bad_feedbacks)}")
        return bad_feedbacks

    async def _enrich_with_context(self, feedbacks: list[dict]) -> list[dict]:
        """
        通过 room_id 关联数据库，为每条差评补充对话上下文（前 5 轮）

        :param feedbacks: 差评反馈列表
        :return: 带有 context 字段的 Bad Case 列表
        """
        bad_cases = []
        db_session = get_session()

        for fb in feedbacks:
            case = {
                "timestamp": fb.get("timestamp", ""),
                "user_query": fb.get("user_query", ""),
                "ai_answer": fb.get("message_text", ""),
                "room_id": fb.get("room_id", ""),
                "context": [],  # 对话上下文
            }

            room_id = fb.get("room_id", "")

            # 如果有 room_id 且数据库可用，尝试拉取对话上下文
            if room_id and db_session is not None:
                try:
                    async with db_session as db:
                        # 通过 room_id 找到对应的 ChatSession
                        result = await db.execute(
                            select(ChatSession)
                            .where(ChatSession.room_id == room_id)
                            .order_by(ChatSession.started_at.desc())
                            .limit(1)
                        )
                        session = result.scalar_one_or_none()

                        if session:
                            # 拉取该 session 的最近 10 条消息（约 5 轮对话）
                            msg_result = await db.execute(
                                select(ChatMessage)
                                .where(ChatMessage.session_id == session.id)
                                .order_by(ChatMessage.created_at.desc())
                                .limit(10)
                            )
                            messages = msg_result.scalars().all()
                            # 反转为时间正序
                            messages.reverse()

                            case["context"] = [
                                {
                                    "role": m.role,
                                    "content": m.content[:300],  # 截断防止过长
                                }
                                for m in messages
                            ]
                except Exception as e:
                    logger.warning(f"[QualityAnalysis] 拉取 room={room_id} 上下文失败: {e}")

            bad_cases.append(case)

        return bad_cases

    async def fetch_bad_cases(self, days: int = 7) -> list[dict]:
        """
        完整的 Bad Case 提取流程：读 JSONL + 关联 DB 上下文

        :param days: 回溯天数
        :return: Bad Case 列表
        """
        feedbacks = self._read_dislike_feedbacks(days)
        if not feedbacks:
            return []

        bad_cases = await self._enrich_with_context(feedbacks)
        return bad_cases

    def get_bad_case_stats(self, days: int = 7) -> dict:
        """
        获取差评统计摘要（不涉及 DB，响应快）

        :param days: 回溯天数
        :return: 统计数据
        """
        feedbacks = self._read_dislike_feedbacks(days)

        # 同时统计全量
        total_count = 0
        like_count = 0
        dislike_count = 0

        if FEEDBACK_FILE.exists():
            try:
                with open(FEEDBACK_FILE, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            record = json.loads(line)
                            total_count += 1
                            fb_type = record.get("feedback", "")
                            if fb_type == "like":
                                like_count += 1
                            elif fb_type == "dislike":
                                dislike_count += 1
                        except json.JSONDecodeError:
                            continue
            except Exception as e:
                logger.error(f"[QualityAnalysis] 统计失败: {e}")

        return {
            "days": days,
            "recent_dislike_count": len(feedbacks),
            "total_feedback": total_count,
            "total_like": like_count,
            "total_dislike": dislike_count,
            "dislike_rate": round(dislike_count / total_count * 100, 1) if total_count > 0 else 0,
        }

    # ------------------------------------------------------------------
    # 2. LLM 流式诊断
    # ------------------------------------------------------------------

    def _format_bad_cases(self, bad_cases: list[dict]) -> str:
        """
        将 Bad Case 列表格式化为 Prompt 可读的文本

        :param bad_cases: Bad Case 列表
        :return: 格式化文本
        """
        parts = []
        for i, case in enumerate(bad_cases, 1):
            context_lines = []
            for msg in case.get("context", []):
                role_label = "User" if msg["role"] == "user" else "AI"
                context_lines.append(f"  {role_label}: {msg['content']}")
            context_str = "\n".join(context_lines) if context_lines else "  (无上下文)"

            parts.append(
                f"<case {i}>\n"
                f"时间: {case.get('timestamp', '未知')}\n"
                f"上下文:\n{context_str}\n"
                f"用户最后提问: {case.get('user_query', '未知')}\n"
                f"AI 回答: {case.get('ai_answer', '未知')}  (被用户踩)\n"
                f"</case {i}>"
            )

        return "\n\n".join(parts)

    async def stream_analysis_report(self, bad_cases: list[dict]) -> AsyncGenerator[str, None]:
        """
        构造 Evaluator Prompt，调用 LLM 流式生成诊断报告

        :param bad_cases: Bad Case 列表
        :return: 异步生成器，逐块产出文本
        """
        if not self.client:
            yield "[ERROR] LLM 客户端未初始化，请检查 ARK_API_KEY 配置"
            return

        if not bad_cases:
            yield "[INFO] 没有差评数据，无需分析"
            return

        # 最多取 20 条，避免 Prompt 过长
        cases_to_analyze = bad_cases[:20]
        bad_cases_text = self._format_bad_cases(cases_to_analyze)
        prompt_content = EVALUATOR_PROMPT.format(bad_cases_text=bad_cases_text)

        messages = [
            {"role": "system", "content": "你是一个专业的 AI 质量评估专家，擅长分析对话系统的缺陷并给出 Prompt 优化建议。"},
            {"role": "user", "content": prompt_content},
        ]

        try:
            logger.info(f"[QualityAnalysis] 开始流式诊断，共 {len(cases_to_analyze)} 条 Bad Case")

            stream = await self.client.chat.completions.create(
                model=get_endpoint(),
                messages=messages,
                temperature=0.3,  # 诊断分析偏确定性
                stream=True,
            )

            async for chunk in stream:
                if chunk and chunk.choices:
                    delta = chunk.choices[0].delta
                    if delta and delta.content:
                        yield delta.content

        except Exception as e:
            logger.error(f"[QualityAnalysis] LLM 流式调用失败: {e}")
            yield f"\n\n[ERROR] 分析过程出错: {str(e)}"


# 单例
quality_analysis_service = QualityAnalysisService()
