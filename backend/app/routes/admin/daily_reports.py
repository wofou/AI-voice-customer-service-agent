"""
Admin — 运营日报 API
GET /api/admin/daily-reports          — 日报列表
GET /api/admin/daily-reports/latest   — 最新一期日报
GET /api/admin/daily-reports/{date}   — 查看某天的日报
POST /api/admin/daily-reports/run     — 手动触发分析（异步）
"""

import logging
from datetime import date, datetime, timezone

from fastapi import APIRouter, Query, HTTPException
from sqlalchemy import select, desc, text

from app.models.user import get_session

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/api/admin/daily-reports")
async def list_reports(
    limit: int = Query(30, ge=1, le=100, description="返回条数"),
    offset: int = Query(0, ge=0, description="偏移量"),
):
    """获取日报列表（分页）"""
    db_session = get_session()
    if db_session is None:
        raise HTTPException(status_code=500, detail="数据库未初始化")

    async with db_session as db:
        # 检查表是否存在
        result = await db.execute(text(
            "SELECT EXISTS (SELECT FROM information_schema.tables "
            "WHERE table_name = 'analysis_reports')"
        ))
        if not result.scalar():
            return {"success": True, "data": {"reports": [], "total": 0}}

        # 查询列表（不返回完整报告内容，节省带宽）
        result = await db.execute(text("""
            SELECT id, date, LEFT(report_md, 500) as preview,
                   stats_json, created_at
            FROM analysis_reports
            ORDER BY date DESC
            LIMIT :limit OFFSET :offset
        """), {"limit": limit, "offset": offset})
        rows = result.fetchall()

        # 总数
        count_result = await db.execute(text(
            "SELECT COUNT(*) FROM analysis_reports"
        ))
        total = count_result.scalar()

        reports = []
        for row in rows:
            stats = row[3] if row[3] else {}
            reports.append({
                "id": row[0],
                "date": str(row[1]),
                "preview": row[2],
                "total_sessions": stats.get("total_sessions", 0) if isinstance(stats, dict) else 0,
                "short_rate": stats.get("short_rate", 0) if isinstance(stats, dict) else 0,
                "handoff_count": stats.get("handoff_count", 0) if isinstance(stats, dict) else 0,
                "created_at": str(row[4]) if row[4] else None,
            })

        return {"success": True, "data": {"reports": reports, "total": total}}


@router.get("/api/admin/daily-reports/latest")
async def get_latest_report():
    """获取最新一期日报"""
    db_session = get_session()
    if db_session is None:
        raise HTTPException(status_code=500, detail="数据库未初始化")

    async with db_session as db:
        result = await db.execute(text(
            "SELECT EXISTS (SELECT FROM information_schema.tables "
            "WHERE table_name = 'analysis_reports')"
        ))
        if not result.scalar():
            raise HTTPException(status_code=404, detail="尚无分析报告（analysis_reports 表不存在）")

        result = await db.execute(text("""
            SELECT id, date, report_md, stats_json, bad_cases_json, created_at
            FROM analysis_reports
            ORDER BY date DESC
            LIMIT 1
        """))
        row = result.fetchone()

        if not row:
            raise HTTPException(status_code=404, detail="尚无分析报告")

        return {
            "success": True,
            "data": {
                "id": row[0],
                "date": str(row[1]),
                "report_md": row[2],
                "stats_json": row[3],
                "bad_cases_json": row[4],
                "created_at": str(row[5]) if row[5] else None,
            },
        }


@router.get("/api/admin/daily-reports/{report_date}")
async def get_report_by_date(report_date: str):
    """查看某天的日报"""
    db_session = get_session()
    if db_session is None:
        raise HTTPException(status_code=500, detail="数据库未初始化")

    # 校验日期格式
    try:
        target_date = datetime.strptime(report_date, "%Y-%m-%d").date()
    except ValueError:
        raise HTTPException(status_code=400, detail="日期格式错误，应为 YYYY-MM-DD")

    async with db_session as db:
        result = await db.execute(text(
            "SELECT EXISTS (SELECT FROM information_schema.tables "
            "WHERE table_name = 'analysis_reports')"
        ))
        if not result.scalar():
            raise HTTPException(status_code=404, detail="analysis_reports 表不存在")

        result = await db.execute(text("""
            SELECT id, date, report_md, stats_json, bad_cases_json, created_at
            FROM analysis_reports
            WHERE date = :date
        """), {"date": report_date})
        row = result.fetchone()

        if not row:
            raise HTTPException(status_code=404, detail=f"未找到 {report_date} 的分析报告")

        return {
            "success": True,
            "data": {
                "id": row[0],
                "date": str(row[1]),
                "report_md": row[2],
                "stats_json": row[3],
                "bad_cases_json": row[4],
                "created_at": str(row[5]) if row[5] else None,
            },
        }
