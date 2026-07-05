"""
运营分析报告模型（AnalysisReport）

存储 daily_analysis.py 生成的每日分析报告，
管理后台通过 API 查看历史报告。
"""

from datetime import datetime, timezone

from sqlalchemy import Column, Integer, Date, Text, JSON, DateTime

from app.models.user import Base


class AnalysisReport(Base):
    """运营分析报告表"""
    __tablename__ = "analysis_reports"

    id = Column(Integer, primary_key=True, autoincrement=True)

    # 分析日期（唯一，每天一份）
    date = Column(Date, unique=True, nullable=False, index=True, comment="分析日期")

    # 报告内容
    report_md = Column(Text, nullable=True, comment="完整 Markdown 报告")
    stats_json = Column(JSON, nullable=True, comment="原始统计数据")
    bad_cases_json = Column(JSON, nullable=True, comment="Bad Case 列表")

    # 时间
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        comment="生成时间",
    )
