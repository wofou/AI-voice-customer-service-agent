"""
积分服务
核心业务：签到、兑换对话、积分流水查询
"""

import logging
from datetime import datetime, timezone, date, timedelta

from sqlalchemy import select, func, desc

from app.models.user import get_session, User
from app.models.points import PointsAccount, PointsTransaction, CheckinRecord

logger = logging.getLogger(__name__)

# ====== 签到奖励配置 ======
BASE_CHECKIN_POINTS = 10       # 基础签到积分
EXCHANGE_RATE = 50             # 50 积分 = 1 次额外对话
STREAK_BONUS = {
    3: 5,    # 连续 3 天额外 +5
    7: 10,   # 连续 7 天额外 +10
    14: 15,  # 连续 14 天额外 +15
    30: 20,  # 连续 30 天额外 +20
}


class PointsService:
    """积分系统服务"""

    def _calc_bonus(self, streak: int) -> int:
        """根据连续签到天数计算额外加成积分"""
        bonus = 0
        for threshold, extra in sorted(STREAK_BONUS.items()):
            if streak >= threshold:
                bonus = extra  # 取最高匹配档位
        return bonus

    async def get_or_create_account(self, user_id: int) -> dict:
        """获取积分账户，不存在则自动创建"""
        db_session = get_session()
        if db_session is None:
            return {"balance": 0, "total_earned": 0, "total_spent": 0}

        async with db_session as db:
            result = await db.execute(
                select(PointsAccount).where(PointsAccount.user_id == user_id)
            )
            account = result.scalar_one_or_none()

            if not account:
                account = PointsAccount(user_id=user_id, balance=0, total_earned=0, total_spent=0)
                db.add(account)
                await db.commit()
                await db.refresh(account)

            return {
                "balance": account.balance,
                "total_earned": account.total_earned,
                "total_spent": account.total_spent,
            }

    async def get_checkin_status(self, user_id: int) -> dict:
        """查询今日签到状态 + 连续天数"""
        db_session = get_session()
        if db_session is None:
            return {"checked_today": False, "streak_days": 0}

        today = date.today()

        async with db_session as db:
            # 查今天的签到记录
            result = await db.execute(
                select(CheckinRecord).where(
                    CheckinRecord.user_id == user_id,
                    CheckinRecord.checkin_date == today,
                )
            )
            today_record = result.scalar_one_or_none()

            if today_record:
                return {
                    "checked_today": True,
                    "streak_days": today_record.streak_days,
                    "points_awarded": today_record.points_awarded,
                }

            # 没签到，计算昨天的连续天数
            yesterday = today - timedelta(days=1)
            result = await db.execute(
                select(CheckinRecord).where(
                    CheckinRecord.user_id == user_id,
                    CheckinRecord.checkin_date == yesterday,
                )
            )
            yesterday_record = result.scalar_one_or_none()
            streak = yesterday_record.streak_days if yesterday_record else 0

            return {
                "checked_today": False,
                "streak_days": streak,  # 昨日的连续天数（签到后会+1）
            }

    async def checkin(self, user_id: int) -> dict:
        """
        执行签到
        返回: {success, points_awarded, streak_days, bonus, balance}
        """
        db_session = get_session()
        if db_session is None:
            return {"success": False, "error": "数据库不可用"}

        today = date.today()

        async with db_session as db:
            # 1. 防重复签到
            existing = await db.execute(
                select(CheckinRecord).where(
                    CheckinRecord.user_id == user_id,
                    CheckinRecord.checkin_date == today,
                )
            )
            if existing.scalar_one_or_none():
                return {"success": False, "error": "今日已签到，明天再来吧"}

            # 2. 计算连续天数
            yesterday = today - timedelta(days=1)
            result = await db.execute(
                select(CheckinRecord).where(
                    CheckinRecord.user_id == user_id,
                    CheckinRecord.checkin_date == yesterday,
                )
            )
            yesterday_record = result.scalar_one_or_none()
            streak = (yesterday_record.streak_days if yesterday_record else 0) + 1

            # 3. 计算积分
            bonus = self._calc_bonus(streak)
            points = BASE_CHECKIN_POINTS + bonus

            # 4. 写签到记录
            record = CheckinRecord(
                user_id=user_id,
                checkin_date=today,
                streak_days=streak,
                points_awarded=points,
            )
            db.add(record)

            # 5. 写积分流水
            memo = f"每日签到（连续第{streak}天）"
            if bonus > 0:
                memo += f"，含连续签到加成 +{bonus}"
            tx = PointsTransaction(
                user_id=user_id,
                amount=points,
                type="checkin",
                memo=memo,
            )
            db.add(tx)

            # 6. 更新积分账户
            acct_result = await db.execute(
                select(PointsAccount).where(PointsAccount.user_id == user_id)
            )
            account = acct_result.scalar_one_or_none()
            if not account:
                account = PointsAccount(user_id=user_id, balance=0, total_earned=0, total_spent=0)
                db.add(account)
                await db.flush()

            account.balance += points
            account.total_earned += points
            account.updated_at = datetime.now(timezone.utc)

            await db.commit()

            logger.info(f"[Points] 用户签到: user={user_id}, streak={streak}, points={points}, balance={account.balance}")

            return {
                "success": True,
                "points_awarded": points,
                "base_points": BASE_CHECKIN_POINTS,
                "bonus": bonus,
                "streak_days": streak,
                "balance": account.balance,
            }

    async def exchange(self, user_id: int, count: int = 1) -> dict:
        """
        积分兑换额外对话次数
        count: 兑换次数（每次消耗 EXCHANGE_RATE 积分）
        """
        if count < 1 or count > 10:
            return {"success": False, "error": "兑换次数需在 1-10 之间"}

        cost = count * EXCHANGE_RATE

        db_session = get_session()
        if db_session is None:
            return {"success": False, "error": "数据库不可用"}

        async with db_session as db:
            # 1. 查余额
            acct_result = await db.execute(
                select(PointsAccount).where(PointsAccount.user_id == user_id)
            )
            account = acct_result.scalar_one_or_none()
            if not account or account.balance < cost:
                return {
                    "success": False,
                    "error": f"积分不足，需要 {cost} 积分，当前余额 {account.balance if account else 0}",
                }

            # 2. 扣减积分
            account.balance -= cost
            account.total_spent += cost
            account.updated_at = datetime.now(timezone.utc)

            # 3. 写流水
            tx = PointsTransaction(
                user_id=user_id,
                amount=-cost,
                type="exchange",
                memo=f"兑换 {count} 次额外对话（消耗 {cost} 积分）",
            )
            db.add(tx)

            # 4. 增加用户对话次数（通过 daily_limit 字段）
            user_result = await db.execute(
                select(User).where(User.id == user_id)
            )
            user = user_result.scalar_one_or_none()
            if user:
                # daily_limit 为 NULL 表示无限（不修改）；有值则增加
                current_limit = user.daily_limit or 0
                user.daily_limit = current_limit + count

            await db.commit()

            logger.info(f"[Points] 积分兑换: user={user_id}, cost={cost}, extra_rounds={count}, balance={account.balance}")

            return {
                "success": True,
                "cost": cost,
                "extra_rounds": count,
                "remaining_balance": account.balance,
            }

    async def get_transactions(self, user_id: int, page: int = 1, page_size: int = 20) -> dict:
        """获取积分流水（分页）"""
        db_session = get_session()
        if db_session is None:
            return {"items": [], "total": 0}

        async with db_session as db:
            # 总数
            count_result = await db.execute(
                select(func.count(PointsTransaction.id)).where(
                    PointsTransaction.user_id == user_id
                )
            )
            total = count_result.scalar() or 0

            # 分页查询
            result = await db.execute(
                select(PointsTransaction)
                .where(PointsTransaction.user_id == user_id)
                .order_by(desc(PointsTransaction.created_at))
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
            transactions = result.scalars().all()

            return {
                "items": [
                    {
                        "id": t.id,
                        "amount": t.amount,
                        "type": t.type,
                        "memo": t.memo,
                        "created_at": t.created_at.isoformat() if t.created_at else None,
                    }
                    for t in transactions
                ],
                "total": total,
                "page": page,
                "page_size": page_size,
            }

    async def get_full_status(self, user_id: int) -> dict:
        """获取完整积分状态（合并账户 + 签到状态，减少请求次数）"""
        account = await self.get_or_create_account(user_id)
        checkin = await self.get_checkin_status(user_id)

        return {
            **account,
            **checkin,
            "exchange_rate": EXCHANGE_RATE,
        }


# 单例
points_service = PointsService()
