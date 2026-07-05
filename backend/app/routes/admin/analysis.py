"""
Admin — 对话质量分析 API
GET /api/admin/analysis/bad-cases                    — 差评统计与列表预览
GET /api/admin/analysis/prompt-optimization-stream   — SSE 流式输出 Prompt 优化诊断报告
GET /api/admin/analysis/daily-report-stream          — SSE 流式输出运营全景分析报告
"""

import json
import logging
from decimal import Decimal

from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import text

from app.services.quality_analysis_service import quality_analysis_service
from app.services.llm_client import get_ark_client, get_endpoint, get_llm_semaphore
from app.models.user import get_session

logger = logging.getLogger(__name__)

router = APIRouter()


def _json_default(obj):
    """处理 Decimal 等特殊类型的 JSON 序列化"""
    if isinstance(obj, Decimal):
        return float(obj)
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


# ====== 运营全景分析 Prompt ======
_DAILY_ANALYSIS_PROMPT = """你是一个 AI 销售助手的运营分析专家。以下是运营数据摘要（分析周期：{period}）。

## RAG 检索质量统计
{rag_stats}

## Bad Case 明细（用户问了但知识库答不上来）
{bad_cases}

## 对话质量
- 总对话数: {total_sessions}
- 短对话(≤2轮): {short_sessions} ({short_rate}%)
- 转人工请求: {handoff_count}
- 转人工原因: {handoff_reasons}

## 转化数据
- 线索数: {leads_count}
- 确认线索: {confirmed_leads}

请完成以下分析，输出格式为 Markdown：

### 🚨 关键发现（最多 5 条）
列出最需要关注的问题，按严重程度排序。每条包含具体数据支撑。

### 🔍 知识库缺口
分析 Bad Case 列表，归纳知识库需要补充哪些主题的文档。给出具体的文档标题建议。

### 💡 策略优化建议
针对转化率低或 Bad Case 多的意图，给出策略调整方向（strategy_injector 中使用）。

### ✅ 今日优先行动项（最多 3 条）
给出最应该立即执行的优化操作，按优先级排序。每条给出操作步骤。

注意：
- 如果数据量太少（总对话<5），直接说明数据量不足，无法给出有效分析
- 如果各项指标都很好（Bad Case<2, 短对话率<20%），给出正面总结
- 语气专业简洁，像发给运营团队的日报"""


@router.get("/api/admin/analysis/bad-cases")
async def get_bad_cases(
    days: int = Query(7, ge=1, le=90, description="回溯天数"),
):
    """
    获取差评统计摘要 + Bad Case 列表预览
    这是一个轻量接口，不调用 LLM，用于前端展示统计数据
    """
    # 统计数据（仅读 JSONL，快速返回）
    stats = quality_analysis_service.get_bad_case_stats(days)

    # Bad Case 列表（含 DB 上下文，较重但可接受）
    bad_cases = await quality_analysis_service.fetch_bad_cases(days)

    # 返回前裁剪，仅返回摘要信息（避免传输过大）
    preview_cases = []
    for case in bad_cases[:50]:  # 最多返回 50 条预览
        preview_cases.append({
            "timestamp": case.get("timestamp", ""),
            "user_query": case.get("user_query", "")[:100],
            "ai_answer": case.get("ai_answer", "")[:200],
            "has_context": len(case.get("context", [])) > 0,
            "context_count": len(case.get("context", [])),
        })

    return {
        "success": True,
        "data": {
            "stats": stats,
            "cases": preview_cases,
            "total_cases": len(bad_cases),
        },
    }


@router.get("/api/admin/analysis/prompt-optimization-stream")
async def prompt_optimization_stream(
    days: int = Query(7, ge=1, le=90, description="回溯天数"),
):
    """
    SSE 流式输出 Prompt 优化诊断报告
    前端通过 fetch + ReadableStream 或 EventSource 接收
    """
    # 提取 Bad Case（含对话上下文）
    bad_cases = await quality_analysis_service.fetch_bad_cases(days)

    if not bad_cases:
        # 无差评数据，返回提示信息（仍用 SSE 格式，保持前端处理一致性）
        async def empty_stream():
            event_data = json.dumps(
                {"content": f"✅ 近 {days} 天内没有差评反馈数据，无需诊断分析。", "done": True},
                ensure_ascii=False,
            )
            yield f"data: {event_data}\n\n"

        return StreamingResponse(
            empty_stream(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",  # 禁用 Nginx 缓冲
            },
        )

    # 流式生成诊断报告
    async def analysis_stream():
        """SSE 事件流生成器"""
        try:
            # 先发送开始事件，告知前端 Bad Case 数量
            start_data = json.dumps(
                {"type": "start", "total_cases": len(bad_cases), "analyzing_cases": min(len(bad_cases), 20)},
                ensure_ascii=False,
            )
            yield f"data: {start_data}\n\n"

            # 流式输出 LLM 诊断内容
            async for text_chunk in quality_analysis_service.stream_analysis_report(bad_cases):
                event_data = json.dumps(
                    {"type": "content", "content": text_chunk},
                    ensure_ascii=False,
                )
                yield f"data: {event_data}\n\n"

            # 发送结束事件
            done_data = json.dumps({"type": "done"}, ensure_ascii=False)
            yield f"data: {done_data}\n\n"

        except Exception as e:
            logger.error(f"[Analysis] SSE 流异常: {e}")
            error_data = json.dumps(
                {"type": "error", "message": str(e)},
                ensure_ascii=False,
            )
            yield f"data: {error_data}\n\n"

    return StreamingResponse(
        analysis_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


# ====== 运营全景分析（daily_analysis 逻辑的 Web 版本） ======

async def _query_rag_stats(db, days: int) -> tuple:
    """查询 RAG 检索质量统计"""
    result = await db.execute(text("""
        SELECT
            COALESCE(intent, 'unknown') as intent,
            COUNT(*) as total,
            ROUND(AVG(top_score)::numeric, 2) as avg_score,
            COUNT(*) FILTER (WHERE top_score < 0.3 OR top_score IS NULL) as bad_cases,
            COUNT(*) FILTER (WHERE filtered_count = 0) as zero_results
        FROM rag_query_logs
        WHERE created_at >= NOW() - MAKE_INTERVAL(days => :days)
        GROUP BY COALESCE(intent, 'unknown')
        ORDER BY bad_cases DESC
    """), {"days": days})
    rows = result.fetchall()

    if not rows:
        return "暂无 RAG 检索数据", "暂无 Bad Case"

    stats_lines = ["| 意图 | 总量 | 平均分 | Bad Case | 零结果 |",
                   "|------|------|--------|----------|--------|"]
    for row in rows:
        stats_lines.append(f"| {row[0]} | {row[1]} | {row[2] or 'N/A'} | {row[3]} | {row[4]} |")
    rag_stats = "\n".join(stats_lines)

    result2 = await db.execute(text("""
        SELECT original_query, COALESCE(intent, 'unknown') as intent,
               COALESCE(top_score, 0) as top_score, filtered_count
        FROM rag_query_logs
        WHERE created_at >= NOW() - MAKE_INTERVAL(days => :days)
          AND (top_score < 0.3 OR top_score IS NULL OR filtered_count = 0 OR intent = 'unknown')
        ORDER BY COALESCE(top_score, 0) ASC
        LIMIT 15
    """), {"days": days})
    bad_rows = result2.fetchall()

    if not bad_rows:
        bad_cases = "无 Bad Case，检索质量良好 ✅"
    else:
        bc_lines = ["| 用户问题 | 意图 | 得分 | 过滤后结果数 |",
                    "|---------|------|------|------------|"]
        for br in bad_rows:
            q = br[0][:40] + "..." if len(br[0]) > 40 else br[0]
            bc_lines.append(f"| {q} | {br[1]} | {br[2]:.2f} | {br[3]} |")
        bad_cases = "\n".join(bc_lines)

    return rag_stats, bad_cases


async def _query_chat_stats(db, days: int) -> dict:
    """查询对话质量统计"""
    result = await db.execute(text("""
        SELECT
            COUNT(*) as total,
            COUNT(*) FILTER (WHERE message_count <= 2) as short_sessions,
            ROUND(AVG(message_count)::numeric, 1) as avg_rounds
        FROM chat_sessions
        WHERE started_at >= NOW() - MAKE_INTERVAL(days => :days)
    """), {"days": days})
    row = result.fetchone()
    total = row[0] if row else 0
    short = row[1] if row else 0

    result2 = await db.execute(text("""
        SELECT reason, priority, COUNT(*) as cnt
        FROM handoff_requests
        WHERE created_at >= NOW() - MAKE_INTERVAL(days => :days)
        GROUP BY reason, priority
        ORDER BY cnt DESC LIMIT 10
    """), {"days": days})
    handoff_rows = result2.fetchall()
    handoff_count = sum(r[2] for r in handoff_rows)
    handoff_reasons = "; ".join(
        f"{r[0][:30]}({r[1]}, {r[2]}次)" for r in handoff_rows
    ) if handoff_rows else "无"

    return {
        "total_sessions": total,
        "short_sessions": short,
        "short_rate": round(short / total * 100, 1) if total > 0 else 0,
        "avg_rounds": row[2] if row else 0,
        "handoff_count": handoff_count,
        "handoff_reasons": handoff_reasons,
    }


async def _query_crm_stats(db, days: int) -> dict:
    """查询 CRM 转化统计"""
    result = await db.execute(text("""
        SELECT
            COUNT(*) as total_leads,
            COUNT(*) FILTER (WHERE status = 'confirmed') as confirmed
        FROM crm_leads
        WHERE created_at >= NOW() - MAKE_INTERVAL(days => :days)
    """), {"days": days})
    row = result.fetchone()
    return {
        "leads_count": row[0] if row else 0,
        "confirmed_leads": row[1] if row else 0,
    }


@router.get("/api/admin/analysis/daily-report-stream")
async def daily_report_stream(
    days: int = Query(7, ge=1, le=90, description="回溯天数"),
):
    """
    SSE 流式输出运营全景分析报告
    整合 RAG 质量、对话质量、CRM 转化的全面分析
    """
    async def report_stream():
        try:
            db_session = get_session()
            if db_session is None:
                yield _sse_event({"type": "error", "message": "数据库未初始化"})
                return

            async with db_session as db:
                # 1. 数据采集阶段 — 逐步推送进度
                yield _sse_event({"type": "start", "message": "正在采集数据..."})

                yield _sse_event({"type": "progress", "step": "正在分析 RAG 检索质量..."})
                rag_stats, bad_cases = await _query_rag_stats(db, days)

                yield _sse_event({"type": "progress", "step": "正在分析对话质量..."})
                chat_stats = await _query_chat_stats(db, days)

                yield _sse_event({"type": "progress", "step": "正在统计 CRM 转化率..."})
                crm_stats = await _query_crm_stats(db, days)

                # 2. 先输出数据概览
                period = f"最近 {days} 天" if days > 1 else "昨日"
                overview = f"""## 📈 数据概览（{period}）

| 指标 | 数值 |
|------|------|
| 总对话数 | {chat_stats['total_sessions']} |
| 平均对话轮次 | {chat_stats['avg_rounds']} |
| 短对话(≤2轮) | {chat_stats['short_sessions']} ({chat_stats['short_rate']}%) |
| 转人工次数 | {chat_stats['handoff_count']} |
| CRM 线索数 | {crm_stats['leads_count']} |
| 确认线索 | {crm_stats['confirmed_leads']} |

## 🔎 RAG 检索质量

{rag_stats}

## ❌ Bad Case 明细

{bad_cases}

---

"""
                yield _sse_event({"type": "content", "content": overview})

                # 3. LLM 诊断
                yield _sse_event({"type": "progress", "step": "正在调用 AI 生成诊断报告..."})

                client = get_ark_client()
                if not client:
                    yield _sse_event({"type": "content", "content": "⚠️ LLM 客户端未配置，无法生成 AI 诊断。"})
                    yield _sse_event({"type": "done"})
                    return

                stats_data = {
                    "period": period,
                    "rag_stats": rag_stats,
                    "bad_cases": bad_cases,
                    **chat_stats,
                    **crm_stats,
                }
                prompt = _DAILY_ANALYSIS_PROMPT.format(**stats_data)

                async with get_llm_semaphore():
                    stream = await client.chat.completions.create(
                        model=get_endpoint(),
                        messages=[{"role": "user", "content": prompt}],
                        temperature=0.3,
                        max_tokens=2000,
                        stream=True,
                    )

                    async for chunk in stream:
                        if chunk.choices and chunk.choices[0].delta.content:
                            yield _sse_event({"type": "content", "content": chunk.choices[0].delta.content})

                yield _sse_event({"type": "done"})

        except Exception as e:
            logger.error(f"[DailyReport] SSE 流异常: {e}", exc_info=True)
            yield _sse_event({"type": "error", "message": str(e)})

    return StreamingResponse(
        report_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


def _sse_event(data: dict) -> str:
    """格式化 SSE 事件"""
    return f"data: {json.dumps(data, ensure_ascii=False, default=_json_default)}\n\n"
