"""
反馈存储服务
将用户对 AI 回答的点赞/踩反馈持久化到 JSONL 文件
"""

import json
import logging
from pathlib import Path
from datetime import datetime, timezone

logger = logging.getLogger(__name__)

# 反馈数据文件路径（项目 data/ 目录下）
FEEDBACK_FILE = Path(__file__).parent.parent.parent / "data" / "feedback.jsonl"


class FeedbackService:
    """反馈数据存储服务（JSON Lines 格式，每行一条记录）"""

    def __init__(self):
        # 确保 data 目录存在
        FEEDBACK_FILE.parent.mkdir(parents=True, exist_ok=True)

    def save(self, message_text: str, feedback: str,
             room_id: str | None = None, user_query: str | None = None) -> dict:
        """
        保存一条反馈记录

        :param message_text: AI 回答文本
        :param feedback: "like" 或 "dislike"
        :param room_id: 房间 ID（可选，用于关联会话）
        :param user_query: 用户原始问题（可选，用于追溯上下文）
        :return: 保存的记录
        """
        record = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "feedback": feedback,
            "message_text": message_text[:500],  # 截断防止过长
            "user_query": (user_query or "")[:200],
            "room_id": room_id or "",
        }

        try:
            with open(FEEDBACK_FILE, "a", encoding="utf-8") as f:
                f.write(json.dumps(record, ensure_ascii=False) + "\n")
            logger.info(f"[Feedback] 已保存反馈: {feedback} | room={room_id}")
        except Exception as e:
            logger.error(f"[Feedback] 保存失败: {e}")
            raise

        return record

    def get_stats(self) -> dict:
        """读取反馈统计汇总"""
        stats = {"total": 0, "like": 0, "dislike": 0}

        if not FEEDBACK_FILE.exists():
            return stats

        try:
            with open(FEEDBACK_FILE, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        record = json.loads(line)
                        stats["total"] += 1
                        fb = record.get("feedback", "")
                        if fb in stats:
                            stats[fb] += 1
                    except json.JSONDecodeError:
                        continue
        except Exception as e:
            logger.error(f"[Feedback] 读取统计失败: {e}")

        return stats

    def get_list(self, page: int = 1, page_size: int = 20,
                 keyword: str = "", feedback_type: str = "") -> dict:
        """
        获取反馈列表（分页、搜索、筛选）

        :param page: 页码
        :param page_size: 每页条数
        :param keyword: 搜索关键词（匹配 AI 回答或用户问题）
        :param feedback_type: 筛选类型 "like" / "dislike" / "" 全部
        :return: {items, total, page, page_size}
        """
        all_records = []

        if not FEEDBACK_FILE.exists():
            return {"items": [], "total": 0, "page": page, "page_size": page_size}

        try:
            with open(FEEDBACK_FILE, "r", encoding="utf-8") as f:
                for idx, line in enumerate(f):
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        record = json.loads(line)
                        record["_index"] = idx  # 记录行号，用于删除
                        all_records.append(record)
                    except json.JSONDecodeError:
                        continue
        except Exception as e:
            logger.error(f"[Feedback] 读取列表失败: {e}")
            return {"items": [], "total": 0, "page": page, "page_size": page_size}

        # 按时间倒序
        all_records.reverse()

        # 筛选类型
        if feedback_type in ("like", "dislike"):
            all_records = [r for r in all_records if r.get("feedback") == feedback_type]

        # 关键词搜索
        if keyword:
            kw = keyword.lower()
            all_records = [
                r for r in all_records
                if kw in (r.get("message_text", "")).lower()
                or kw in (r.get("user_query", "")).lower()
            ]

        total = len(all_records)

        # 分页
        start = (page - 1) * page_size
        end = start + page_size
        items = all_records[start:end]

        return {
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
        }

    def delete_by_index(self, index: int) -> bool:
        """
        删除指定行号的反馈记录

        :param index: 记录在文件中的行号（0-based）
        :return: 是否成功
        """
        if not FEEDBACK_FILE.exists():
            return False

        try:
            with open(FEEDBACK_FILE, "r", encoding="utf-8") as f:
                lines = f.readlines()

            if index < 0 or index >= len(lines):
                return False

            # 删除指定行
            lines.pop(index)

            with open(FEEDBACK_FILE, "w", encoding="utf-8") as f:
                f.writelines(lines)

            logger.info(f"[Feedback] 已删除第 {index} 行反馈记录")
            return True
        except Exception as e:
            logger.error(f"[Feedback] 删除失败: {e}")
            return False


# 单例
feedback_service = FeedbackService()
