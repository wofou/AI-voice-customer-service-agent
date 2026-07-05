"""
CRM 线索沉淀服务
负责：将命中标签的对话转化为结构化线索记录，写入 crm_leads 表。
利用 PostgreSQL ON CONFLICT 实现幂等（同一 session_id 不重复创建）。
"""

import logging
from typing import Optional

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.models.user import get_session
from app.models.crm import CrmLead

logger = logging.getLogger(__name__)


class CrmLeadService:
    """CRM 线索沉淀 —— 创建、查询、更新线索记录"""

    async def create_lead(
        self,
        user_id: Optional[int],
        session_id: int,
        tags: list[str],
        source: str = "rtc",
        summary: Optional[str] = None,
        evidence: Optional[str] = None,
        rule_snapshot: Optional[list[dict]] = None,
    ) -> Optional[int]:
        """
        创建或跳过一条线索记录（幂等：session_id 唯一约束）。

        :param user_id: 用户ID（游客为 None）
        :param session_id: 会话ID（幂等依据）
        :param tags: 命中的标签名列表
        :param source: 来源渠道
        :param summary: 对话摘要
        :param evidence: 判定证据
        :param rule_snapshot: 命中规则快照
        :return: 新建的 lead_id，若已存在则返回 None
        """
        db_session = get_session()
        if db_session is None:
            logger.warning("[CrmLead] 数据库不可用，跳过线索创建")
            return None

        async with db_session as db:
            # 使用 PostgreSQL ON CONFLICT DO NOTHING 实现幂等
            stmt = (
                pg_insert(CrmLead)
                .values(
                    user_id=user_id,
                    session_id=session_id,
                    tags=tags,
                    source=source,
                    summary=summary,
                    evidence=evidence,
                    rule_snapshot=rule_snapshot,
                    status="pending",
                )
                .on_conflict_do_nothing(constraint="uq_crm_leads_session_id")
                .returning(CrmLead.id)
            )

            result = await db.execute(stmt)
            await db.commit()

            row = result.fetchone()
            if row:
                lead_id = row[0]
                logger.info(
                    f"[CrmLead] 线索创建成功: lead_id={lead_id}, "
                    f"session={session_id}, tags={tags}"
                )
                return lead_id
            else:
                logger.info(f"[CrmLead] 线索已存在，跳过: session={session_id}")
                return None

    async def get_lead_by_session(self, session_id: int) -> Optional[dict]:
        """根据 session_id 查询线索记录"""
        db_session = get_session()
        if db_session is None:
            return None

        async with db_session as db:
            result = await db.execute(
                select(CrmLead).where(CrmLead.session_id == session_id)
            )
            lead = result.scalar_one_or_none()
            if not lead:
                return None

            return self._lead_to_dict(lead)

    async def list_leads(
        self,
        page: int = 1,
        page_size: int = 20,
        tag_filter: Optional[str] = None,
        status_filter: Optional[str] = None,
    ) -> dict:
        """
        分页查询线索列表（供管理后台使用）

        :param tag_filter: 按标签名筛选（模糊匹配 JSON 数组）
        :param status_filter: 按状态筛选
        :return: {"items": [...], "total": N, "page": N, "page_size": N}
        """
        from sqlalchemy import func, desc, cast, String

        db_session = get_session()
        if db_session is None:
            return {"items": [], "total": 0, "page": page, "page_size": page_size}

        async with db_session as db:
            base_query = select(CrmLead)
            count_query = select(func.count(CrmLead.id))

            # 状态筛选
            if status_filter:
                base_query = base_query.where(CrmLead.status == status_filter)
                count_query = count_query.where(CrmLead.status == status_filter)

            # 标签筛选（PostgreSQL JSON 包含查询）
            if tag_filter:
                base_query = base_query.where(
                    cast(CrmLead.tags, String).contains(tag_filter)
                )
                count_query = count_query.where(
                    cast(CrmLead.tags, String).contains(tag_filter)
                )

            # 总数
            total_result = await db.execute(count_query)
            total = total_result.scalar() or 0

            # 分页
            result = await db.execute(
                base_query
                .order_by(desc(CrmLead.created_at))
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
            leads = result.scalars().all()

            return {
                "items": [self._lead_to_dict(l) for l in leads],
                "total": total,
                "page": page,
                "page_size": page_size,
            }

    async def update_status(self, lead_id: int, status: str) -> bool:
        """更新线索状态: pending → confirmed / rejected"""
        db_session = get_session()
        if db_session is None:
            return False

        async with db_session as db:
            result = await db.execute(
                select(CrmLead).where(CrmLead.id == lead_id)
            )
            lead = result.scalar_one_or_none()
            if not lead:
                return False

            lead.status = status
            await db.commit()
            logger.info(f"[CrmLead] 线索状态更新: lead_id={lead_id}, status={status}")
            return True

    @staticmethod
    def _lead_to_dict(lead: CrmLead) -> dict:
        """将 ORM 对象序列化为字典"""
        return {
            "id": lead.id,
            "user_id": lead.user_id,
            "session_id": lead.session_id,
            "tags": lead.tags or [],
            "source": lead.source,
            "summary": lead.summary,
            "evidence": lead.evidence,
            "status": lead.status,
            "created_at": lead.created_at.isoformat() if lead.created_at else None,
        }


# 单例
crm_lead_service = CrmLeadService()
