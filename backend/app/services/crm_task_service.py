"""
CRM 跟进任务服务
负责：根据线索自动创建跟进任务，管理任务状态流转。
"""

import logging
from datetime import datetime, timezone, timedelta
from typing import Optional

from sqlalchemy import select, func, desc

from app.models.user import get_session
from app.models.crm import CrmFollowTask

logger = logging.getLogger(__name__)

# ====== 默认任务模板配置 ======
_DEFAULT_TASK_TEMPLATES = {
    "AI助手机构": {
        "title_prefix": "【AI助手机构线索】",
        "priority": "high",
        "sla_hours": 24,  # 24 小时内跟进
        "description_template": "自动识别的AI助手机构线索，请尽快跟进。\n线索摘要: {summary}\n判定依据: {evidence}",
    },
    # 后续可扩展更多标签的任务模板
    "_default": {
        "title_prefix": "【CRM 线索跟进】",
        "priority": "medium",
        "sla_hours": 48,
        "description_template": "系统自动识别的线索，请跟进。\n线索摘要: {summary}",
    },
}


class CrmTaskService:
    """CRM 跟进任务 —— 创建、查询、状态流转"""

    async def create_follow_task(
        self,
        lead_id: int,
        tag_name: str,
        summary: Optional[str] = None,
        evidence: Optional[str] = None,
        assignee_id: Optional[int] = None,
    ) -> Optional[int]:
        """
        根据线索和命中标签创建跟进任务。

        :param lead_id: 线索ID
        :param tag_name: 命中的标签名（用于选择任务模板）
        :param summary: 对话摘要（填入任务描述）
        :param evidence: 判定依据（填入任务描述）
        :param assignee_id: 负责人ID（None=待分配）
        :return: 新任务 ID
        """
        db_session = get_session()
        if db_session is None:
            return None

        # 选择任务模板
        template = _DEFAULT_TASK_TEMPLATES.get(
            tag_name,
            _DEFAULT_TASK_TEMPLATES["_default"],
        )

        title = f"{template['title_prefix']}跟进线索 #{lead_id}"
        description = template["description_template"].format(
            summary=summary or "无",
            evidence=evidence or "无",
        )
        due_at = datetime.now(timezone.utc) + timedelta(hours=template["sla_hours"])

        async with db_session as db:
            task = CrmFollowTask(
                lead_id=lead_id,
                title=title,
                description=description,
                priority=template["priority"],
                status="todo",
                assignee_id=assignee_id,
                due_at=due_at,
            )
            db.add(task)
            await db.commit()
            await db.refresh(task)

            logger.info(
                f"[CrmTask] 跟进任务创建: task_id={task.id}, lead={lead_id}, "
                f"tag={tag_name}, priority={template['priority']}, "
                f"due={due_at.isoformat()}"
            )
            return task.id

    async def list_tasks(
        self,
        page: int = 1,
        page_size: int = 20,
        status_filter: Optional[str] = None,
        priority_filter: Optional[str] = None,
    ) -> dict:
        """
        分页查询跟进任务（供管理后台使用）

        :return: {"items": [...], "total": N, ...}
        """
        db_session = get_session()
        if db_session is None:
            return {"items": [], "total": 0, "page": page, "page_size": page_size}

        async with db_session as db:
            base_query = select(CrmFollowTask)
            count_query = select(func.count(CrmFollowTask.id))

            if status_filter:
                base_query = base_query.where(CrmFollowTask.status == status_filter)
                count_query = count_query.where(CrmFollowTask.status == status_filter)

            if priority_filter:
                base_query = base_query.where(CrmFollowTask.priority == priority_filter)
                count_query = count_query.where(CrmFollowTask.priority == priority_filter)

            total_result = await db.execute(count_query)
            total = total_result.scalar() or 0

            result = await db.execute(
                base_query
                .order_by(desc(CrmFollowTask.created_at))
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
            tasks = result.scalars().all()

            return {
                "items": [self._task_to_dict(t) for t in tasks],
                "total": total,
                "page": page,
                "page_size": page_size,
            }

    async def update_task_status(self, task_id: int, status: str) -> bool:
        """
        更新任务状态: todo → in_progress → done / cancelled

        :param task_id: 任务 ID
        :param status: 目标状态
        :return: 是否更新成功
        """
        db_session = get_session()
        if db_session is None:
            return False

        async with db_session as db:
            result = await db.execute(
                select(CrmFollowTask).where(CrmFollowTask.id == task_id)
            )
            task = result.scalar_one_or_none()
            if not task:
                return False

            task.status = status
            if status in ("done", "cancelled"):
                task.completed_at = datetime.now(timezone.utc)

            await db.commit()
            logger.info(f"[CrmTask] 任务状态更新: task_id={task_id}, status={status}")
            return True

    @staticmethod
    def _task_to_dict(task: CrmFollowTask) -> dict:
        """ORM → dict"""
        return {
            "id": task.id,
            "lead_id": task.lead_id,
            "title": task.title,
            "description": task.description,
            "priority": task.priority,
            "status": task.status,
            "assignee_id": task.assignee_id,
            "due_at": task.due_at.isoformat() if task.due_at else None,
            "completed_at": task.completed_at.isoformat() if task.completed_at else None,
            "created_at": task.created_at.isoformat() if task.created_at else None,
        }


# 单例
crm_task_service = CrmTaskService()
