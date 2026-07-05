"""
长期记忆服务
核心业务：从对话中提取记忆、注入到 System Prompt、查询/管理记忆
"""

import json
import logging
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select, delete

from app.models.user import get_session
from app.models.memory import UserMemory

logger = logging.getLogger(__name__)

# ====== 记忆提取 Prompt（指导 LLM 从对话中萃取用户画像） ======
_EXTRACT_PROMPT = """你是一个用户画像分析专家。请仔细阅读以下对话记录，从中提取属于「用户」的固定背景信息、偏好、习惯等。

## 提取规则
1. 只提取用户**明确说出**的信息，绝对禁止推测或编造。
2. 如果对话中没有任何有价值的个人信息，返回空数组 `[]`。
3. 分类(category)取值范围：basic_info（姓名/职业/城市等）、preference（饮食/风格/兴趣等）、fact（客观事实）、habit（作息/习惯等）。
4. key 使用简短的英文标识（如 career, city, diet, hobby）。
5. value 使用中文描述，保持简洁（20字以内）。
6. 如果用户表达了与「旧记忆」矛盾的新信息，以新信息为准。

## 当前已有的旧记忆
{existing_memories}

## 对话记录
{conversation}

## 输出格式
严格输出 JSON 数组，无需其他文字：
[{{"category": "basic_info", "key": "career", "value": "前端程序员", "confidence": 0.9}}]
"""


class MemoryService:
    """用户长期记忆服务"""

    async def get_memories(self, user_id: int) -> list[dict]:
        """获取某用户的全部记忆"""
        db_session = get_session()
        if db_session is None:
            return []

        async with db_session as db:
            result = await db.execute(
                select(UserMemory)
                .where(UserMemory.user_id == user_id)
                .order_by(UserMemory.category, UserMemory.key)
            )
            memories = result.scalars().all()

            return [
                {
                    "id": m.id,
                    "category": m.category,
                    "key": m.key,
                    "value": m.value,
                    "confidence": m.confidence,
                    "updated_at": m.updated_at.isoformat() if m.updated_at else None,
                }
                for m in memories
            ]

    def format_memories_for_prompt(self, memories: list[dict]) -> str:
        """将记忆列表格式化为可注入 System Prompt 的文本块"""
        if not memories:
            return ""

        lines = ["### 用户专属档案（请在对话中自然地体现你对用户的了解）"]
        for m in memories:
            lines.append(f"- {m['key']}: {m['value']}")
        return "\n".join(lines)

    async def extract_from_session(
        self,
        user_id: int,
        session_id: int,
    ) -> int:
        """
        从已结束的对话中异步提取记忆。
        返回新增/更新的记忆条数。

        调用链路：chat_service.end_session → asyncio.create_task → 本方法
        """
        from app.services.chat_service import chat_service

        # 1. 获取对话消息
        messages = await chat_service.get_session_messages(session_id)
        if not messages or len(messages) < 3:
            # 对话太短（少于3条消息），跳过提取
            logger.info(f"[Memory] 会话 {session_id} 消息过少({len(messages)}条)，跳过记忆提取")
            return 0

        # 2. 获取已有记忆（用于比对/覆写）
        existing = await self.get_memories(user_id)
        existing_text = "无" if not existing else json.dumps(
            [{"key": m["key"], "value": m["value"]} for m in existing],
            ensure_ascii=False,
        )

        # 3. 构造对话文本
        conversation_text = "\n".join([
            f"{'用户' if m['role'] == 'user' else 'AI'}: {m['content']}"
            for m in messages
            if m.get("content")
        ])

        # 4. 调用 LLM 提取
        extracted = await self._call_llm_extract(
            conversation_text,
            existing_text,
        )

        if not extracted:
            logger.info(f"[Memory] 会话 {session_id} 未提取到有价值的记忆")
            return 0

        # 5. Upsert 写入数据库
        count = await self._upsert_memories(user_id, session_id, extracted)
        logger.info(f"[Memory] 用户 {user_id} 从会话 {session_id} 提取到 {count} 条记忆")
        return count

    async def _call_llm_extract(
        self,
        conversation: str,
        existing_memories: str,
    ) -> list[dict]:
        """调用 LLM 提取用户记忆（返回解析后的 JSON 列表）"""
        from app.services.llm_client import get_ark_client, get_endpoint
        from app.services.llm_utils import extract_json_from_llm

        try:
            client = get_ark_client()
            if not client:
                logger.warning("[Memory] LLM 客户端不可用，跳过记忆提取")
                return []

            prompt = _EXTRACT_PROMPT.format(
                existing_memories=existing_memories,
                conversation=conversation[:3000],  # 截断防止超长
            )

            response = await client.chat.completions.create(
                model=get_endpoint(),
                messages=[{"role": "user", "content": prompt}],
                temperature=0.1,  # 低温度，追求精确
                max_tokens=500,
            )

            content = response.choices[0].message.content.strip()
            result = extract_json_from_llm(content)
            if isinstance(result, list):
                return result
            return []

        except Exception as e:
            logger.error(f"[Memory] LLM 提取调用失败: {e}")
            return []

    async def _upsert_memories(
        self,
        user_id: int,
        session_id: int,
        items: list[dict],
    ) -> int:
        """批量 Upsert 记忆条目"""
        db_session = get_session()
        if db_session is None:
            return 0

        count = 0
        async with db_session as db:
            for item in items:
                key = item.get("key", "").strip()
                value = item.get("value", "").strip()
                category = item.get("category", "general").strip()
                confidence = float(item.get("confidence", 1.0))

                if not key or not value:
                    continue

                # 查找已有记录
                result = await db.execute(
                    select(UserMemory).where(
                        UserMemory.user_id == user_id,
                        UserMemory.key == key,
                    )
                )
                existing = result.scalar_one_or_none()

                if existing:
                    # 更新已有记忆
                    existing.value = value
                    existing.category = category
                    existing.confidence = confidence
                    existing.source_session_id = session_id
                    existing.updated_at = datetime.now(timezone.utc)
                else:
                    # 新增记忆
                    memory = UserMemory(
                        user_id=user_id,
                        category=category,
                        key=key,
                        value=value,
                        source_session_id=session_id,
                        confidence=confidence,
                    )
                    db.add(memory)
                count += 1

            await db.commit()
        return count

    async def delete_memory(self, user_id: int, memory_id: int) -> bool:
        """用户手动删除某条记忆"""
        db_session = get_session()
        if db_session is None:
            return False

        async with db_session as db:
            result = await db.execute(
                select(UserMemory).where(
                    UserMemory.id == memory_id,
                    UserMemory.user_id == user_id,
                )
            )
            memory = result.scalar_one_or_none()
            if memory:
                await db.delete(memory)
                await db.commit()
                logger.info(f"[Memory] 用户 {user_id} 删除记忆: {memory.key}")
                return True
            return False

    async def clear_all(self, user_id: int) -> int:
        """清空某用户的全部记忆"""
        db_session = get_session()
        if db_session is None:
            return 0

        async with db_session as db:
            result = await db.execute(
                delete(UserMemory).where(UserMemory.user_id == user_id)
            )
            await db.commit()
            count = result.rowcount
            logger.info(f"[Memory] 用户 {user_id} 清空了 {count} 条记忆")
            return count


# 单例
memory_service = MemoryService()
