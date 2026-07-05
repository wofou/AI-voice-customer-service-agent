"""
用户数据模型 + 数据库引擎初始化
使用 SQLAlchemy 2.0 异步引擎 + asyncpg 驱动
"""

import logging
from datetime import datetime, timezone

from sqlalchemy import Column, Integer, String, DateTime, Boolean
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import declarative_base

from app.config import settings

logger = logging.getLogger(__name__)

Base = declarative_base()


class User(Base):
    """用户表"""
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    phone = Column(String(20), unique=True, nullable=False, index=True, comment="手机号")
    password_hash = Column(String(128), nullable=False, comment="bcrypt 密码哈希")
    nickname = Column(String(50), nullable=True, comment="昵称")
    avatar_url = Column(String(500), nullable=True, comment="头像 URL")
    is_admin = Column(Boolean, default=False, nullable=False, comment="是否管理员")
    status = Column(String(20), default="active", nullable=False, comment="账号状态: active/banned")
    daily_limit = Column(Integer, nullable=True, comment="每日对话上限（NULL=用全局默认）")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), comment="注册时间")
    last_login = Column(DateTime(timezone=True), nullable=True, comment="最近登录时间")


# ====== 数据库引擎（延迟初始化） ======
_engine = None
_async_session_factory = None


def _get_async_url(url: str) -> str:
    """将 postgresql:// 转为 postgresql+asyncpg://"""
    if url.startswith("postgresql://"):
        return url.replace("postgresql://", "postgresql+asyncpg://", 1)
    return url


async def init_db():
    """初始化数据库连接池并创建表（应用启动时调用）"""
    global _engine, _async_session_factory

    db_url = settings.DATABASE_URL
    if not db_url:
        logger.warning("⚠️ DATABASE_URL 未配置，用户认证功能不可用")
        return

    async_url = _get_async_url(db_url)
    _engine = create_async_engine(async_url, echo=False, pool_size=5, max_overflow=10)
    _async_session_factory = async_sessionmaker(_engine, class_=AsyncSession, expire_on_commit=False)

    # 自动建表（仅创建不存在的表，不会修改已有表结构）
    # 显式导入所有模型，确保 Base.metadata 包含所有表
    import app.models.chat  # noqa: F401 — ChatSession, ChatMessage 表
    import app.models.course  # noqa: F401 — Course 表
    import app.models.ai_config  # noqa: F401 — AiConfig 表
    import app.models.token_usage  # noqa: F401 — TokenUsage 表
    import app.models.crm  # noqa: F401 — CrmLead, CrmFollowTask, CrmTagRule 表
    import app.models.points  # noqa: F401 — 积分系统表
    import app.models.memory  # noqa: F401 — 用户长期记忆表
    import app.models.preference  # noqa: F401 — 用户偏好配置表
    import app.models.question  # noqa: F401 — 面试题库表
    import app.models.interview  # noqa: F401 — 模拟面试结果表
    import app.models.tutorial  # noqa: F401 — 教程表
    import app.models.rag_log  # noqa: F401 — RAG 查询日志表
    import app.models.business_fact  # noqa: F401 — 关键业务事实表
    import app.models.handoff  # noqa: F401 — 人工转接请求表
    import app.models.handoff_message  # noqa: F401 — 转人工聊天消息表
    async with _engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    # ---- 自动迁移：给已有表添加新列（create_all 不会修改已有表） ----
    try:
        async with _engine.begin() as conn:
            from sqlalchemy import text, inspect as sa_inspect

            def _get_columns(connection):
                insp = sa_inspect(connection)
                try:
                    return [c["name"] for c in insp.get_columns("handoff_requests")]
                except Exception:
                    return []

            existing_cols = await conn.run_sync(_get_columns)
            if existing_cols:  # 表存在才迁移
                migrations = [
                    ("room_id", "VARCHAR(100)"),
                    ("task_id", "VARCHAR(100)"),
                ]
                for col_name, col_type in migrations:
                    if col_name not in existing_cols:
                        await conn.execute(text(
                            f"ALTER TABLE handoff_requests ADD COLUMN {col_name} {col_type}"
                        ))
                        logger.info(f"🔧 [Migration] handoff_requests 添加列: {col_name}")
                # 确保 room_id 有索引
                if "room_id" not in existing_cols:
                    try:
                        await conn.execute(text(
                            "CREATE INDEX IF NOT EXISTS ix_handoff_requests_room_id "
                            "ON handoff_requests (room_id)"
                        ))
                    except Exception:
                        pass  # 索引已存在
    except Exception as e:
        logger.warning(f"⚠️ 自动迁移检查跳过: {e}")

    logger.info("✅ 数据库初始化完成，所有表已就绪")


async def close_db():
    """关闭数据库连接池（应用关闭时调用）"""
    global _engine
    if _engine:
        await _engine.dispose()
        logger.info("✅ 数据库连接池已关闭")


def get_session() -> AsyncSession | None:
    """获取数据库会话（调用方负责 async with）"""
    if _async_session_factory is None:
        return None
    return _async_session_factory()
