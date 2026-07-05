"""
RAG 查询日志模型

记录每次 RAG 检索的完整信息，用于：
1. 分析检索质量（score 分布、意图分类准确率）
2. 调优 score 阈值
3. 发现 Bad Case（问的和答的不匹配）
"""

from datetime import datetime, timezone

from sqlalchemy import Column, Integer, String, Float, DateTime, Text, JSON

from app.models.user import Base


class RagQueryLog(Base):
    """RAG 查询日志表"""
    __tablename__ = "rag_query_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)

    # 查询信息
    original_query = Column(String(500), nullable=False, comment="用户原始问题")
    rewritten_query = Column(String(500), nullable=True, comment="改写后的检索 query")
    intent = Column(String(50), nullable=True, comment="意图分类")

    # 检索结果
    result_count = Column(Integer, default=0, comment="原始结果数")
    filtered_count = Column(Integer, default=0, comment="过滤后结果数")
    top_score = Column(Float, nullable=True, comment="最高 score")
    results_json = Column(JSON, nullable=True, comment="检索结果详情 [{content, score}]")

    # 性能
    latency_ms = Column(Integer, default=0, comment="总耗时(毫秒)")
    query_latency_ms = Column(Integer, default=0, comment="Query 理解耗时(毫秒)")

    # 上下文
    user_id = Column(String(100), nullable=True, comment="用户 ID")
    session_id = Column(String(100), nullable=True, comment="会话 ID")

    # 时间
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        index=True,
        comment="创建时间",
    )
