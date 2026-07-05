"""
📊 AI助手 运营日报 — 自动化分析脚本

每天凌晨由 cron 触发，自动分析昨日数据并生成诊断报告。

分析模块：
  1. RAG 检索质量巡检 — Bad Case、知识库缺口
  2. 对话质量分析   — 短对话、转人工、满意度
  3. CRM 转化率     — 线索生成与确认
  4. LLM 智能诊断   — Doubao-pro 生成结构化报告

用法:
  # 分析昨天的数据
  python scripts/daily_analysis.py

  # 分析最近 3 天
  python scripts/daily_analysis.py --days 3

  # 跳过 LLM 诊断（只输出原始数据）
  python scripts/daily_analysis.py --no-llm

  # 推送到企业微信
  python scripts/daily_analysis.py --webhook https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=xxx
"""

import asyncio
import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

# 添加项目路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.chdir(os.path.join(os.path.dirname(__file__), ".."))

from dotenv import load_dotenv
load_dotenv()


def _json_default(obj):
    """JSON 序列化扩展：处理 Decimal 等 PostgreSQL 返回类型"""
    if isinstance(obj, Decimal):
        return float(obj)
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


# ====== 分析 Prompt ======
_ANALYSIS_PROMPT = """你是一个 AI 销售助手的运营分析专家。以下是运营数据摘要（分析周期：{period}）。

## RAG 检索质量统计
{rag_stats}

## Bad Case 明细（用户问了但知识库答不上来）
{bad_cases}

## 对话质量
- 总对话数: {total_sessions}
- 短对话(≤2轮): {short_sessions} ({short_rate}%)
- 转人工请求: {handoff_count}
- 转人工原因: {handoff_reasons}

## 转化数据
- 线索数: {leads_count}
- 确认线索: {confirmed_leads}

请完成以下分析，输出格式为 Markdown：

### 🚨 关键发现（最多 5 条）
列出最需要关注的问题，按严重程度排序。每条包含具体数据支撑。

### 🔍 知识库缺口
分析 Bad Case 列表，归纳知识库需要补充哪些主题的文档。给出具体的文档标题建议。

### 💡 策略优化建议
针对转化率低或 Bad Case 多的意图，给出策略调整方向（strategy_injector 中使用）。

### ✅ 今日优先行动项（最多 3 条）
给出最应该立即执行的优化操作，按优先级排序。每条给出操作步骤。

注意：
- 如果数据量太少（总对话<5），直接说明数据量不足，无法给出有效分析
- 如果各项指标都很好（Bad Case<2, 短对话率<20%），给出正面总结
- 语气专业简洁，像发给运营团队的日报"""


async def get_db_session():
    """创建异步数据库会话"""
    from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
    from sqlalchemy.orm import sessionmaker

    db_url = os.getenv("DATABASE_URL", "")
    if not db_url:
        print("❌ DATABASE_URL 未配置")
        sys.exit(1)

    # 同步 URL → 异步 URL
    if "postgresql://" in db_url and "+asyncpg" not in db_url:
        db_url = db_url.replace("postgresql://", "postgresql+asyncpg://", 1)

    engine = create_async_engine(db_url)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    return engine, async_session


async def query_rag_stats(db, days: int) -> tuple[str, str]:
    """查询 RAG 检索质量统计"""
    from sqlalchemy import text

    # 意图分布 + Bad Case 统计
    result = await db.execute(text("""
        SELECT
            COALESCE(intent, 'unknown') as intent,
            COUNT(*) as total,
            ROUND(AVG(top_score)::numeric, 2) as avg_score,
            COUNT(*) FILTER (WHERE top_score < 0.3 OR top_score IS NULL) as bad_cases,
            COUNT(*) FILTER (WHERE filtered_count = 0) as zero_results
        FROM rag_query_logs
        WHERE created_at >= NOW() - MAKE_INTERVAL(days => :days)
        GROUP BY COALESCE(intent, 'unknown')
        ORDER BY bad_cases DESC
    """), {"days": days})
    rows = result.fetchall()

    if not rows:
        return "暂无 RAG 检索数据", "暂无 Bad Case"

    # 格式化统计表
    stats_lines = ["| 意图 | 总量 | 平均分 | Bad Case | 零结果 |",
                   "|------|------|--------|----------|--------|"]
    for row in rows:
        stats_lines.append(
            f"| {row[0]} | {row[1]} | {row[2] or 'N/A'} | {row[3]} | {row[4]} |"
        )
    rag_stats = "\n".join(stats_lines)

    # Bad Case 明细
    result2 = await db.execute(text("""
        SELECT original_query, COALESCE(intent, 'unknown') as intent,
               COALESCE(top_score, 0) as top_score, filtered_count
        FROM rag_query_logs
        WHERE created_at >= NOW() - MAKE_INTERVAL(days => :days)
          AND (top_score < 0.3 OR top_score IS NULL OR filtered_count = 0 OR intent = 'unknown')
        ORDER BY COALESCE(top_score, 0) ASC
        LIMIT 15
    """), {"days": days})
    bad_rows = result2.fetchall()

    if not bad_rows:
        bad_cases = "无 Bad Case，检索质量良好 ✅"
    else:
        bc_lines = ["| 用户问题 | 意图 | 得分 | 过滤后结果数 |",
                    "|---------|------|------|------------|"]
        for br in bad_rows:
            query_text = br[0][:40] + "..." if len(br[0]) > 40 else br[0]
            bc_lines.append(f"| {query_text} | {br[1]} | {br[2]:.2f} | {br[3]} |")
        bad_cases = "\n".join(bc_lines)

    return rag_stats, bad_cases


async def query_chat_stats(db, days: int) -> dict:
    """查询对话质量统计"""
    from sqlalchemy import text

    # 总对话数 + 短对话
    result = await db.execute(text("""
        SELECT
            COUNT(*) as total,
            COUNT(*) FILTER (WHERE message_count <= 2) as short_sessions,
            ROUND(AVG(message_count)::numeric, 1) as avg_rounds
        FROM chat_sessions
        WHERE started_at >= NOW() - MAKE_INTERVAL(days => :days)
    """), {"days": days})
    row = result.fetchone()

    total = row[0] if row else 0
    short = row[1] if row else 0
    avg_rounds = row[2] if row else 0

    # 转人工统计
    result2 = await db.execute(text("""
        SELECT reason, priority, COUNT(*) as cnt
        FROM handoff_requests
        WHERE created_at >= NOW() - MAKE_INTERVAL(days => :days)
        GROUP BY reason, priority
        ORDER BY cnt DESC
        LIMIT 10
    """), {"days": days})
    handoff_rows = result2.fetchall()
    handoff_count = sum(r[2] for r in handoff_rows)
    handoff_reasons = "; ".join(
        f"{r[0][:30]}({r[1]}, {r[2]}次)" for r in handoff_rows
    ) if handoff_rows else "无"

    return {
        "total_sessions": total,
        "short_sessions": short,
        "short_rate": round(short / total * 100, 1) if total > 0 else 0,
        "avg_rounds": avg_rounds,
        "handoff_count": handoff_count,
        "handoff_reasons": handoff_reasons,
    }


async def query_crm_stats(db, days: int) -> dict:
    """查询 CRM 转化统计"""
    from sqlalchemy import text

    result = await db.execute(text("""
        SELECT
            COUNT(*) as total_leads,
            COUNT(*) FILTER (WHERE status = 'confirmed') as confirmed
        FROM crm_leads
        WHERE created_at >= NOW() - MAKE_INTERVAL(days => :days)
    """), {"days": days})
    row = result.fetchone()

    return {
        "leads_count": row[0] if row else 0,
        "confirmed_leads": row[1] if row else 0,
    }


async def generate_llm_report(stats_data: dict) -> str:
    """调用 Doubao-pro 生成诊断报告"""
    try:
        from volcenginesdkarkruntime import AsyncArk

        api_key = os.getenv("ARK_API_KEY", "")
        endpoint = os.getenv("ARK_ENDPOINT_ID", "")
        if not api_key or not endpoint:
            return "⚠️ ARK_API_KEY 或 ARK_ENDPOINT_ID 未配置，跳过 LLM 诊断"

        client = AsyncArk(
            base_url="https://ark.cn-beijing.volces.com/api/v3",
            api_key=api_key,
            timeout=60,
        )

        prompt = _ANALYSIS_PROMPT.format(**stats_data)

        response = await client.chat.completions.create(
            model=endpoint,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,
            max_tokens=2000,
        )

        return response.choices[0].message.content

    except Exception as e:
        return f"⚠️ LLM 诊断调用失败: {e}"


async def save_report(db, date_str: str, report_md: str, stats_json: dict,
                      bad_cases_list: list):
    """保存报告到数据库（如果表存在）"""
    from sqlalchemy import text

    try:
        # 检查表是否存在
        result = await db.execute(text(
            "SELECT EXISTS (SELECT FROM information_schema.tables "
            "WHERE table_name = 'analysis_reports')"
        ))
        table_exists = result.scalar()
        if not table_exists:
            print("ℹ️  analysis_reports 表不存在，跳过数据库写入（仅输出文件）")
            return

        # Upsert（同一天只保留一份报告）
        await db.execute(text("""
            INSERT INTO analysis_reports (date, report_md, stats_json, bad_cases_json, created_at)
            VALUES (:date, :report, :stats, :bad_cases, NOW())
            ON CONFLICT (date) DO UPDATE SET
                report_md = EXCLUDED.report_md,
                stats_json = EXCLUDED.stats_json,
                bad_cases_json = EXCLUDED.bad_cases_json,
                created_at = NOW()
        """), {
            "date": date_str,
            "report": report_md,
            "stats": json.dumps(stats_json, ensure_ascii=False, default=_json_default),
            "bad_cases": json.dumps(bad_cases_list, ensure_ascii=False, default=_json_default),
        })
        await db.commit()
        print(f"✅ 报告已写入 analysis_reports 表 (date={date_str})")

    except Exception as e:
        print(f"⚠️  数据库写入失败（不影响文件输出）: {e}")


async def push_to_wechat(webhook_url: str, summary: str):
    """推送摘要到企业微信"""
    import httpx

    # 企业微信 Markdown 消息有 4096 字节限制，截断
    if len(summary.encode("utf-8")) > 3800:
        summary = summary[:1500] + "\n\n... (完整报告请查看管理后台)"

    try:
        async with httpx.AsyncClient() as client:
            resp = await client.post(webhook_url, json={
                "msgtype": "markdown",
                "markdown": {"content": summary}
            }, timeout=10.0)
            if resp.status_code == 200:
                print(f"✅ 已推送到企业微信")
            else:
                print(f"⚠️  企业微信推送失败: {resp.status_code} {resp.text}")
    except Exception as e:
        print(f"⚠️  企业微信推送异常: {e}")


async def main():
    parser = argparse.ArgumentParser(description="AI助手 运营日报分析脚本")
    parser.add_argument("--days", type=int, default=1, help="分析最近 N 天的数据（默认 1）")
    parser.add_argument("--no-llm", action="store_true", help="跳过 LLM 诊断（仅输出原始统计）")
    parser.add_argument("--webhook", type=str, default="", help="企业微信 Webhook URL")
    args = parser.parse_args()

    days = args.days
    date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    period = f"最近 {days} 天" if days > 1 else "昨日"

    print(f"\n{'='*60}")
    print(f"📊 AI助手 运营日报 — {date_str}")
    print(f"   分析周期: {period}")
    print(f"{'='*60}\n")

    # 连接数据库
    engine, async_session = await get_db_session()

    async with async_session() as db:
        # 1. RAG 质量分析
        print("📡 正在分析 RAG 检索质量...")
        rag_stats, bad_cases = await query_rag_stats(db, days)

        # 2. 对话质量统计
        print("💬 正在分析对话质量...")
        chat_stats = await query_chat_stats(db, days)

        # 3. CRM 转化统计
        print("📈 正在统计 CRM 转化率...")
        crm_stats = await query_crm_stats(db, days)

        # 汇总数据
        stats_data = {
            "period": period,
            "rag_stats": rag_stats,
            "bad_cases": bad_cases,
            **chat_stats,
            **crm_stats,
        }

        # 4. LLM 诊断
        if args.no_llm:
            llm_report = "（已跳过 LLM 诊断）"
            print("⏭️  跳过 LLM 诊断")
        else:
            print("🤖 正在调用 Doubao-pro 生成诊断报告...")
            llm_report = await generate_llm_report(stats_data)

        # 5. 拼装最终报告
        report_md = f"""# 📊 AI助手 运营日报 — {date_str}

> 分析周期：{period} | 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}

## 📈 数据概览

| 指标 | 数值 |
|------|------|
| 总对话数 | {chat_stats['total_sessions']} |
| 平均对话轮次 | {chat_stats['avg_rounds']} |
| 短对话(≤2轮) | {chat_stats['short_sessions']} ({chat_stats['short_rate']}%) |
| 转人工次数 | {chat_stats['handoff_count']} |
| CRM 线索数 | {crm_stats['leads_count']} |
| 确认线索 | {crm_stats['confirmed_leads']} |

## 🔎 RAG 检索质量

{rag_stats}

## ❌ Bad Case 明细

{bad_cases}

## 🤖 AI 诊断报告

{llm_report}

---
*本报告由 daily_analysis.py 自动生成*
"""

        # 6. 输出到文件
        report_dir = Path("/app/data/reports") if os.path.exists("/app") else Path("data/reports")
        report_dir.mkdir(parents=True, exist_ok=True)
        report_path = report_dir / f"{date_str}.md"
        report_path.write_text(report_md, encoding="utf-8")
        print(f"\n📄 报告已保存: {report_path}")

        # 7. 写入数据库
        await save_report(db, date_str, report_md, stats_data, [])

        # 8. 企业微信推送
        if args.webhook:
            print("📤 正在推送到企业微信...")
            await push_to_wechat(args.webhook, report_md)

        # 输出到终端
        print(f"\n{'='*60}")
        print(report_md)
        print(f"{'='*60}")

    await engine.dispose()
    print("\n✅ 分析完成")


if __name__ == "__main__":
    asyncio.run(main())
