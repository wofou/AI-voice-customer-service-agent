"""
RAG 查询日志管理 & 分析接口

提供：
1. 日志列表查看（分页、按意图/时间筛选）
2. 统计分析（score 分布、意图分布、阈值建议）
"""

import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Query
from sqlalchemy import select, func, case, desc

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/admin/rag-logs", tags=["admin-rag-logs"])


@router.get("/list")
async def list_rag_logs(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    intent: Optional[str] = Query(None, description="按意图筛选"),
    days: int = Query(7, ge=1, le=90, description="最近 N 天"),
):
    """查看 RAG 查询日志列表"""
    from app.models.user import get_session
    from app.models.rag_log import RagQueryLog

    session = get_session()
    if not session:
        return {"items": [], "total": 0, "message": "数据库未配置"}

    since = datetime.now(timezone.utc) - timedelta(days=days)

    async with session as db:
        # 基础查询
        base_q = select(RagQueryLog).where(RagQueryLog.created_at >= since)
        if intent:
            base_q = base_q.where(RagQueryLog.intent == intent)

        # 总数
        count_q = select(func.count()).select_from(base_q.subquery())
        total = (await db.execute(count_q)).scalar() or 0

        # 分页
        items_q = base_q.order_by(desc(RagQueryLog.created_at)).offset(
            (page - 1) * page_size
        ).limit(page_size)
        result = await db.execute(items_q)
        logs = result.scalars().all()

        return {
            "items": [
                {
                    "id": log.id,
                    "original_query": log.original_query,
                    "rewritten_query": log.rewritten_query,
                    "intent": log.intent,
                    "result_count": log.result_count,
                    "filtered_count": log.filtered_count,
                    "top_score": round(log.top_score, 4) if log.top_score else None,
                    "latency_ms": log.latency_ms,
                    "query_latency_ms": log.query_latency_ms,
                    "results_json": log.results_json,
                    "user_id": log.user_id,
                    "created_at": log.created_at.isoformat() if log.created_at else None,
                }
                for log in logs
            ],
            "total": total,
            "page": page,
            "page_size": page_size,
        }


@router.get("/analysis")
async def analyze_rag_logs(
    days: int = Query(7, ge=1, le=90, description="分析最近 N 天"),
):
    """
    RAG 检索质量分析

    返回：
    - 意图分布统计
    - 各意图的 score 分布（avg/min/max/p50）
    - 零结果率
    - 阈值建议
    """
    from app.models.user import get_session
    from app.models.rag_log import RagQueryLog

    session = get_session()
    if not session:
        return {"message": "数据库未配置"}

    since = datetime.now(timezone.utc) - timedelta(days=days)

    async with session as db:
        # 总体统计
        total_q = select(func.count()).where(RagQueryLog.created_at >= since)
        total = (await db.execute(total_q)).scalar() or 0

        if total == 0:
            return {"message": "暂无数据", "total": 0, "days": days}

        # 按意图分组统计
        intent_stats_q = (
            select(
                RagQueryLog.intent,
                func.count().label("count"),
                func.avg(RagQueryLog.top_score).label("avg_score"),
                func.min(RagQueryLog.top_score).label("min_score"),
                func.max(RagQueryLog.top_score).label("max_score"),
                func.avg(RagQueryLog.latency_ms).label("avg_latency"),
                func.avg(RagQueryLog.query_latency_ms).label("avg_query_latency"),
                func.sum(
                    case((RagQueryLog.filtered_count == 0, 1), else_=0)
                ).label("zero_result_count"),
            )
            .where(RagQueryLog.created_at >= since)
            .group_by(RagQueryLog.intent)
            .order_by(desc("count"))
        )
        result = await db.execute(intent_stats_q)
        intent_rows = result.all()

        intent_stats = []
        for row in intent_rows:
            zero_rate = (row.zero_result_count / row.count * 100) if row.count > 0 else 0
            intent_stats.append({
                "intent": row.intent,
                "count": row.count,
                "pct": round(row.count / total * 100, 1),
                "avg_score": round(row.avg_score, 4) if row.avg_score else None,
                "min_score": round(row.min_score, 4) if row.min_score else None,
                "max_score": round(row.max_score, 4) if row.max_score else None,
                "avg_latency_ms": int(row.avg_latency) if row.avg_latency else None,
                "avg_query_latency_ms": int(row.avg_query_latency) if row.avg_query_latency else None,
                "zero_result_count": row.zero_result_count,
                "zero_result_rate": round(zero_rate, 1),
            })

        # 阈值建议：基于 score 分布
        threshold_suggestions = _suggest_thresholds(intent_stats)

        # 最近的 Bad Cases（有结果但 top_score 很低）
        bad_cases_q = (
            select(RagQueryLog)
            .where(
                RagQueryLog.created_at >= since,
                RagQueryLog.top_score.isnot(None),
                RagQueryLog.top_score < 0.4,
                RagQueryLog.intent != "greeting",
            )
            .order_by(RagQueryLog.top_score)
            .limit(10)
        )
        bad_result = await db.execute(bad_cases_q)
        bad_cases = bad_result.scalars().all()

        return {
            "days": days,
            "total_queries": total,
            "intent_stats": intent_stats,
            "threshold_suggestions": threshold_suggestions,
            "bad_cases": [
                {
                    "original_query": bc.original_query,
                    "rewritten_query": bc.rewritten_query,
                    "intent": bc.intent,
                    "top_score": round(bc.top_score, 4) if bc.top_score else None,
                    "filtered_count": bc.filtered_count,
                    "created_at": bc.created_at.isoformat() if bc.created_at else None,
                }
                for bc in bad_cases
            ],
        }


def _suggest_thresholds(intent_stats: list) -> dict:
    """
    基于 score 统计数据，给出阈值建议

    策略：
    - 如果某意图的 avg_score 很高(>0.5)，可以提高阈值过滤更严格
    - 如果某意图的 avg_score 较低(<0.3)，且 zero_result_rate 高，应降低阈值
    - 如果 zero_result_rate > 50%，说明知识库内容不足或阈值太高
    """
    # 当前阈值
    current = {
        "greeting": 0.0,
        "case_study": 0.30,
        "pricing": 0.35,
        "policy": 0.35,
        "course_info": 0.25,
        "career": 0.25,
        "learning": 0.25,
        "background": 0.25,
    }

    suggestions = {}
    for stat in intent_stats:
        intent = stat["intent"]
        if not intent or intent == "greeting":
            continue

        avg = stat.get("avg_score")
        zero_rate = stat.get("zero_result_rate", 0)
        curr = current.get(intent, 0.20)

        if avg is None:
            suggestions[intent] = {
                "current": curr,
                "suggested": curr,
                "reason": "数据不足，保持当前值",
            }
            continue

        # 零结果率太高 → 降阈值
        if zero_rate > 50:
            new_threshold = max(curr - 0.10, 0.10)
            suggestions[intent] = {
                "current": curr,
                "suggested": round(new_threshold, 2),
                "reason": f"零结果率 {zero_rate}% 过高，建议降低阈值",
                "avg_score": avg,
                "zero_rate": zero_rate,
            }
        # avg_score 明显高于阈值 → 可以提高阈值
        elif avg > curr + 0.15:
            new_threshold = min(round(avg - 0.10, 2), 0.50)
            suggestions[intent] = {
                "current": curr,
                "suggested": new_threshold,
                "reason": f"平均 score {avg:.3f} 远高于阈值，可提高精度",
                "avg_score": avg,
                "zero_rate": zero_rate,
            }
        else:
            suggestions[intent] = {
                "current": curr,
                "suggested": curr,
                "reason": "当前阈值合理",
                "avg_score": avg,
                "zero_rate": zero_rate,
            }

    return suggestions
