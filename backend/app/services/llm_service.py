"""
LLM 流式对话服务
基于火山引擎方舟大模型 AsyncArk 异步 SDK
支持 Function Calling（视频推荐等工具调用）
"""

import asyncio
import logging
from typing import AsyncGenerator
from app.services.llm_client import get_ark_client, get_endpoint, get_llm_semaphore
from app.config import settings

logger = logging.getLogger(__name__)

# ====== Function Calling: 工具定义 ======
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "show_image",
            "description": (
                "展示图片给用户。"
                "★ 必须调用：当【参考知识库】的内容中包含 '[可展示图片]' 标注和图片URL时，必须调用此工具将图片展示给用户。"
                "★ 禁止编造：图片URL必须从知识库原文中提取，严禁自行编造。"
                "★ 禁止念出：不要在语音回答中念出图片链接地址，图片通过此工具展示即可。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {
                        "type": "string",
                        "description": "图片URL（必须从知识库原文中复制，禁止编造）",
                    },
                    "title": {
                        "type": "string",
                        "description": "图片标题或简短描述",
                    },
                },
                "required": ["url"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "suggest_questions",
            "description": (
                ""
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "questions": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "推荐的后续问题列表（2-3个），每个问题简洁明了（15字以内），必须与当前话题紧密相关",
                    }
                },
                "required": ["questions"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "transfer_to_human",
            "description": (
                "转接人工客服。在以下任一情况时必须调用：\n"
                "1. 用户明确说'转人工'、'找人工客服'、'我要找真人'等\n"
                "2. 用户反复问同一个问题你无法给出满意答案（连续3次以上）\n"
                "3. 涉及退款投诉等需要人工处理的事务\n"
                "调用前先用文字安抚用户（如'好的，我帮你转接老师'），再调用此工具。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "reason": {
                        "type": "string",
                        "description": "转接原因（如'用户主动要求'、'无法解答技术问题'、'退款投诉'）",
                    },
                    "priority": {
                        "type": "string",
                        "enum": ["normal", "urgent"],
                        "description": "转接优先级：normal=普通, urgent=紧急（投诉/不满）",
                    },
                },
                "required": ["reason"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "recommend_video",
            "description": (
                "推荐视频给用户。"
                "★ 当知识库内容中包含 '[视频链接' 标注和视频URL时，必须调用此工具将视频推送给用户。"
                "★ 视频URL必须从知识库原文中提取，严禁编造。"
                "★ 不要在语音回答中念出视频链接，视频通过此工具推送即可。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {
                        "type": "string",
                        "description": "视频标题",
                    },
                    "url": {
                        "type": "string",
                        "description": "视频播放链接（必须从知识库原文中复制，禁止编造）",
                    },
                    "cover": {
                        "type": "string",
                        "description": "视频封面图链接（从知识库中提取）",
                    },
                    "duration": {
                        "type": "string",
                        "description": "视频时长，格式如 45:30",
                    },
                },
                "required": ["title", "url"],
            },
        },
    },
]


class LLMService:
    """LLM 流式对话服务（使用原生异步 AsyncArk，无需线程池包装）"""

    def __init__(self):
        self.client = get_ark_client()
        if not self.client:
            logger.warning("LLM 客户端未初始化（通过 llm_client 工厂）")

    async def _build_messages(self, history_messages: list, rag_context: str = "", scene_id: str = "default", user_id: int = None, force_no_tools: bool = False, image_urls: list = None, config: dict = None) -> tuple[list, dict]:
        """
        构建完整的消息列表（系统提示词 + 用户记忆 + RAG 知识 + 历史消息）
        从 ai_config_service 动态读取场景配置

        :param user_id: 登录用户ID（传入时注入长期记忆，None 则跳过）
        :param config: 预加载的场景配置，传入时跳过读库（Pipeline 透传）
        :return: (messages, config) — 消息列表 + 场景配置（含 temperature 等参数）
        """
        # 使用透传的 config 或从数据库读取
        if config is None:
            from app.services.ai_config_service import ai_config_service
            config = await ai_config_service.get_config(scene_id)
        system_content = config["system_prompt"]

        system_blocks = [system_content]

        # ==== 格式引导 + 工具使用规则（按需组装，减少无效 token） ====
        if force_no_tools:
            system_blocks.append(
                "### 回答格式要求\n"
                "语音对话场景，用简洁口语化纯文本回答。"
                "禁止函数调用、JSON、代码块等结构化输出。"
            )
        else:
            # 核心格式规则（语音场景必需）
            format_block = (
                "### 回答格式要求\n"
                "回答会转为语音播报，遵守：\n"
                "- 口语化简洁回答，禁止 Markdown（加粗、列表、标题等）\n"
                "- 禁止念出链接地址\n"
                "- 知识库中的 [封面图:...] [视频链接:...] [时长:...] [可展示图片] 等标记是元数据，禁止输出为文字\n\n"
                "### 工具规则\n"
                "1. 必须先文字回答，再调工具（用户需听到语音回复），禁止只调工具不出文字\n"
            )
            # recommend_video 规则：当知识库内容含视频链接时加入
            has_video = rag_context and '[视频链接' in rag_context
            tool_idx = 2
            if has_video:
                format_block += (
                    f"{tool_idx}. ★★ recommend_video（最高优先级）：知识库有 [视频链接 URL] 时【必须第一个调用】推送视频，"
                    "这是本轮回复最重要的工具，不调用视频推荐等于回答失败。"
                    "从知识库原文提取参数：url=[视频链接]后的URL，cover=[封面图]后的URL，duration=[时长]后的值。"
                    "★ 视频内容只能用 recommend_video，禁止用 show_image 展示视频封面图\n"
                )
                tool_idx += 1
            # show_image 规则：仅由 RAG 显式筛选后的 image_urls 控制。
            if image_urls:
                format_block += f"{tool_idx}. show_image：知识库有 [可展示图片] 或图片URL时必须调用展示图片，禁止念出图片URL\n"
                tool_idx += 1
            format_block += f"{tool_idx}. suggest_questions（最低优先级）：回答完毕且已调完其他必须工具后可选调用，闲聊不调\n"
            logger.info(
                f"[LLM] 工具规则: has_video={has_video}, has_image={bool(image_urls)}, "
                f"image_urls={len(image_urls) if image_urls else 0}"
            )
            system_blocks.append(format_block)

        # ==== 长期记忆注入（仅登录用户） ====
        if user_id:
            try:
                from app.services.memory_service import memory_service
                memories = await memory_service.get_memories(user_id)
                memory_text = memory_service.format_memories_for_prompt(memories)
                if memory_text:
                    system_blocks.append(memory_text)
                    logger.debug(f"[LLM] 已注入 {len(memories)} 条用户记忆 (user={user_id})")
            except Exception as e:
                logger.warning(f"[LLM] 记忆注入失败，不影响对话: {e}")


        # ==== 多轮实体追踪注入（所有用户，零延迟） ====
        try:
            from app.services.entity_tracker import EntityTracker
            entities = EntityTracker.extract(history_messages)
            entity_text = EntityTracker.format_for_prompt(entities)
            if entity_text:
                system_blocks.append(entity_text)
                logger.debug(f"[LLM] 已注入实体上下文: {entities}")
        except Exception as e:
            logger.warning(f"[LLM] 实体追踪注入失败，不影响对话: {e}")

        if rag_context:
            # 核心 RAG 规则（精简合并版，~150 tokens vs 原 ~300 tokens）
            rag_block = (
                "### 参考知识库\n"
                ""
            )
            rag_block += f"\n{rag_context.strip()}"
            # 图片标注（通用：案例喜报 + 聊天素材均适用）
            if image_urls:
                img_lines = "\n".join(
                    f"- [可展示图片] {url}" for url in image_urls
                )
                rag_block += f"\n\n### 知识库附带图片（必须通过 show_image 工具展示，禁止念出URL）\n{img_lines}"
            system_blocks.append(rag_block)
        else:
            # RAG 无结果兜底（精简版，~100 tokens vs 原 ~245 tokens）
            if not force_no_tools:
                system_blocks.append(
                    "### 知识库无匹配\n"
                    ""
                )

        final_system_prompt = "\n\n".join(system_blocks)
        messages = [{"role": "system", "content": final_system_prompt}]

        # ==== 长上下文管理：滑动窗口截断 + 关键消息保留 + 智能摘要 ====
        from app.utils.token_counter import trim_history, count_messages_tokens, estimate_tokens
        # 计算 system prompt 占用的 token，动态调整历史预算
        system_tokens = estimate_tokens(final_system_prompt)
        # 模型窗口 - system占用 - 输出预留 = 可用于历史的预算
        history_budget = max(8192 - system_tokens - 800, 1500)  # 最低保障 1500 tokens
        trimmed_history = await trim_history(history_messages, token_budget=history_budget)
        messages.extend(trimmed_history)

        return messages, config

    async def chat_stream(
        self,
        history_messages: list,
        rag_context: str = "",
        scene_id: str = "default",
        force_no_tools: bool = False,
        user_id: int = None,
        has_image: bool = False,
        image_urls: list = None,
        config: dict = None,
    ) -> AsyncGenerator:
        """
        原生异步流式对话（支持 Function Calling + Vision 多模态双路由）

        :param history_messages: 对话历史（纯文本 or 多模态格式）
        :param rag_context: 从 RAG 检索出来的背景知识
        :param scene_id: 场景标识（从数据库动态读取配置）
        :param force_no_tools: 强制禁用 Function Calling
        :param user_id: 登录用户ID（用于注入长期记忆）
        :param has_image: 是否包含图片（True 时路由到 Vision Endpoint）
        :param image_urls: RAG 检索到的图片URL列表
        :param config: 预加载的场景配置（Pipeline 透传，避免重复读库）
        """
        if not self.client:
            logger.error("LLM 客户端未初始化")
            yield None
            return

        messages, config = await self._build_messages(history_messages, rag_context, scene_id, user_id=user_id, force_no_tools=force_no_tools, image_urls=image_urls, config=config)

        # 从配置中读取 LLM 参数
        temperature = config.get("temperature", 0.3)

        # ====== 双 Endpoint 路由：图片走 Vision，纯文本走默认 ======
        if has_image and settings.ARK_VISION_ENDPOINT_ID:
            endpoint = get_endpoint(vision=True)
            # Vision 模型通常不支持 Function Calling，强制关闭以避免报错
            enable_tools = False
        else:
            endpoint = get_endpoint()
            # 双重控制：场景配置关闭 OR 调用方强制关闭
            enable_tools = config.get("enable_tools", True) and not force_no_tools

        # ====== 根据场景选择工具集 ======
        if enable_tools:
            if scene_id == "mock_interview":
                # 面试场景：面试报告工具 + 图片展示工具
                tools_to_use = INTERVIEW_TOOLS + [TOOLS[0]]
            else:
                # 默认场景：图片展示 + 推荐问题 + 转人工
                tools_to_use = TOOLS
        else:
            tools_to_use = None

        try:
            logger.info(
                f"[LLM] Async stream call (scene={scene_id}, temp={temperature}, "
                f"tools={'on' if enable_tools else 'off'}, vision={has_image}, Endpoint: {endpoint})"
            )

            # 强制硬上限（语音场景需要足够空间给文字回复+多工具调用）
            _MAX_TOKENS_HARD_LIMIT = 600
            db_max_tokens = config.get("max_tokens") or _MAX_TOKENS_HARD_LIMIT
            max_tokens = min(int(db_max_tokens), _MAX_TOKENS_HARD_LIMIT)

            # 并发限流：获取 Semaphore 后才发起 LLM 调用
            semaphore = get_llm_semaphore()
            async with semaphore:
                # 原生异步调用
                stream = await self.client.chat.completions.create(
                    model=endpoint,
                    messages=messages,
                    tools=tools_to_use,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    stream=True,
                    stream_options={"include_usage": True},
                )

                # 原生异步迭代（在 semaphore 内完成整个流式读取）
                async for chunk in stream:
                    yield chunk

        except Exception as e:
            err_str = str(e)
            # 如果是"模型不支持 Function Calling"错误，自动降级重试（无工具）
            if "does not support function calling" in err_str and enable_tools:
                logger.warning("[LLM] 模型不支持 Function Calling，自动降级为无工具模式重试")
                try:
                    async with semaphore:
                        stream = await self.client.chat.completions.create(
                            model=endpoint,
                            messages=messages,
                            tools=None,
                            temperature=temperature,
                            max_tokens=max_tokens,
                            stream=True,
                            stream_options={"include_usage": True},
                        )
                        async for chunk in stream:
                            yield chunk
                    return
                except Exception as e2:
                    logger.error(f"[LLM] 降级重试也失败: {e2}")
                    yield None
                    return

            logger.error(f"[LLM] Call failed: {e}")
            yield None


# 单例
llm_service = LLMService()
