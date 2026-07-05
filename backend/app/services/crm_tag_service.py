"""
CRM 标签规则引擎
负责：加载规则 → 匹配对话内容 → 返回命中标签及判据
支持两种规则类型：
  - keyword: 简单关键词正则匹配（零延迟）
  - llm:     调用大模型做语义分类（适合复杂判定）
"""

import json
import logging
import re
from typing import Optional

from sqlalchemy import select

from app.services.llm_client import get_ark_client, get_endpoint
from app.services.llm_utils import extract_json_from_llm
from app.models.user import get_session
from app.models.crm import CrmTagRule

logger = logging.getLogger(__name__)

# ====== LLM 标签判定 Prompt 模板（默认） ======
_DEFAULT_TAG_PROMPT = """你是一个 CRM 线索分类专家。请分析以下对话内容，判断该用户是否属于"{tag_name}"的潜在线索。

### 对话内容
{conversation_text}

### 判定要求
1. 仅根据对话内容进行判断，不要编造信息。
2. 如果用户提到了与"{tag_name}"相关的意图、需求或背景，判定为命中。

### 输出格式（严格 JSON，不要输出其他内容）
{{"hit": true/false, "reason": "简要说明判定依据（30字以内）", "summary": "对话核心内容摘要（50字以内）"}}"""


class CrmTagService:
    """CRM 标签规则引擎 —— 加载规则并对对话内容进行标签匹配"""

    def __init__(self):
        """初始化 LLM 客户端（通过统一工厂获取）"""
        self.client = get_ark_client()
        if not self.client:
            logger.warning("[CrmTag] LLM 客户端不可用，LLM 标签判定将跳过")

    # ------------------------------------------------------------------
    # 公开方法：对一组对话消息执行全部活跃规则
    # ------------------------------------------------------------------
    async def analyze(self, messages: list[dict]) -> list[dict]:
        """
        对对话消息列表执行所有活跃规则，返回命中结果列表。

        :param messages: [{"role": "user"/"ai", "content": "..."}]
        :return: 命中结果列表，每项包含:
            {
                "tag_name": "AI助手",
                "evidence": "用户提到'想了解机构加盟'",
                "summary": "用户咨询合作细节",
                "rule_id": 1,
                "rule_type": "keyword"
            }
        """
        rules = await self._load_active_rules()
        if not rules:
            logger.info("[CrmTag] 无活跃规则，跳过标签分析")
            return []

        # 将消息拼接为纯文本用于匹配
        conversation_text = self._messages_to_text(messages)
        if not conversation_text.strip():
            return []

        hits = []
        for rule in rules:
            result = await self._evaluate_rule(rule, conversation_text)
            if result:
                hits.append(result)

        logger.info(f"[CrmTag] 分析完成: {len(rules)} 条规则, {len(hits)} 条命中")
        return hits

    # ------------------------------------------------------------------
    # 内部方法：加载规则
    # ------------------------------------------------------------------
    async def _load_active_rules(self) -> list[dict]:
        """从数据库加载所有已启用的标签规则，按优先级降序排列"""
        db_session = get_session()
        if db_session is None:
            return []

        async with db_session as db:
            result = await db.execute(
                select(CrmTagRule)
                .where(CrmTagRule.is_active == True)  # noqa: E712
                .order_by(CrmTagRule.priority.desc())
            )
            rules = result.scalars().all()
            return [
                {
                    "id": r.id,
                    "tag_name": r.tag_name,
                    "rule_type": r.rule_type,
                    "config_json": r.config_json or {},
                    "description": r.description,
                }
                for r in rules
            ]

    # ------------------------------------------------------------------
    # 内部方法：执行单条规则
    # ------------------------------------------------------------------
    async def _evaluate_rule(self, rule: dict, conversation_text: str) -> Optional[dict]:
        """
        执行一条规则，返回命中结果或 None。

        :param rule: 规则字典
        :param conversation_text: 对话纯文本
        :return: 命中详情 dict 或 None
        """
        rule_type = rule["rule_type"]

        if rule_type == "keyword":
            return self._match_keyword(rule, conversation_text)
        elif rule_type == "llm":
            return await self._match_llm(rule, conversation_text)
        else:
            logger.warning(f"[CrmTag] 未知规则类型: {rule_type}, rule_id={rule['id']}")
            return None

    # ------------------------------------------------------------------
    # 关键词匹配
    # ------------------------------------------------------------------
    def _match_keyword(self, rule: dict, text: str) -> Optional[dict]:
        """
        关键词规则匹配。
        config_json 格式: {"keywords": ["AI助手", "机构合作"], "min_hits": 1}
        """
        config = rule["config_json"]
        keywords = config.get("keywords", [])
        min_hits = config.get("min_hits", 1)

        if not keywords:
            return None

        hit_keywords = []
        for kw in keywords:
            if re.search(re.escape(kw), text, re.IGNORECASE):
                hit_keywords.append(kw)

        if len(hit_keywords) >= min_hits:
            evidence = f"命中关键词: {', '.join(hit_keywords)}"
            return {
                "tag_name": rule["tag_name"],
                "evidence": evidence,
                "summary": None,  # 关键词匹配不生成摘要，后续由 lead_service 补充
                "rule_id": rule["id"],
                "rule_type": "keyword",
            }

        return None

    # ------------------------------------------------------------------
    # LLM 语义分类
    # ------------------------------------------------------------------
    async def _match_llm(self, rule: dict, text: str) -> Optional[dict]:
        """
        调用大模型对对话内容进行语义级标签判定。
        config_json 格式: {"prompt_template": "...(可选)", "model_override": null}
        """
        if not self.client:
            logger.warning("[CrmTag] LLM 客户端不可用，跳过 LLM 规则")
            return None

        config = rule["config_json"]
        prompt_tpl = config.get("prompt_template") or _DEFAULT_TAG_PROMPT
        tag_name = rule["tag_name"]

        # 截断对话文本防止 token 超限（取最近 2000 字）
        truncated = text[-2000:] if len(text) > 2000 else text

        prompt_content = prompt_tpl.format(
            tag_name=tag_name,
            conversation_text=truncated,
        )

        try:
            response = await self.client.chat.completions.create(
                model=get_endpoint(),
                messages=[
                    {"role": "system", "content": "你是 CRM 线索分类专家，严格遵循输出格式要求。"},
                    {"role": "user", "content": prompt_content},
                ],
                temperature=0.1,  # 分类任务偏确定性
                max_tokens=200,
            )

            content = response.choices[0].message.content.strip()
            result = extract_json_from_llm(content)

            if isinstance(result, dict) and result.get("hit"):
                return {
                    "tag_name": tag_name,
                    "evidence": result.get("reason", "LLM 判定命中"),
                    "summary": result.get("summary"),
                    "rule_id": rule["id"],
                    "rule_type": "llm",
                }

        except Exception as e:
            logger.error(f"[CrmTag] LLM 调用失败: {e}, rule_id={rule['id']}")

        return None

    # ------------------------------------------------------------------
    # 工具方法
    # ------------------------------------------------------------------
    @staticmethod
    def _messages_to_text(messages: list[dict]) -> str:
        """将对话消息列表转为可阅读的纯文本"""
        lines = []
        for msg in messages:
            role_label = "用户" if msg.get("role") == "user" else "AI"
            content = msg.get("content", "")
            lines.append(f"{role_label}: {content}")
        return "\n".join(lines)


# 单例
crm_tag_service = CrmTagService()
