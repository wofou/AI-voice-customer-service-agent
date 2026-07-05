"""
Chat Pipeline 编排器
将对话处理流程拆分为独立 Stage，按顺序编排执行。

Pipeline 流程:
  InputParser → ContentGuard → IntentClassifier → EmotionTracker → RAGRetriever → StrategyInjector → StreamGenerator

各 Stage 通过 PipelineContext 数据类共享状态。
"""

import time
import logging
from dataclasses import dataclass, field
from typing import AsyncGenerator

from app.services.ai_config_service import ai_config_service

from app.services.intent_classifier import is_chitchat, classify
from app.services.input_parser import parse_image_markers
from app.services.entity_tracker import EntityTracker
from app.services.emotion_tracker import EmotionTracker, EmotionState
from app.services.strategy_injector import enrich as enrich_rag
from app.services.content_guard import check_input, GuardAction, GuardResult, get_competitor_hint
from app.services.stream_filter import FunctionCallFilter
from app.services.usage_recorder import record_if_present
from app.services.rag_service import rag_service
from app.services.llm_service import llm_service

logger = logging.getLogger(__name__)

# chunk 序列化加速：尝试 orjson（约 3-5x 快于 json.dumps），否则回退 Pydantic 默认
try:
    import orjson
    def _fast_dump(chunk) -> str:
        return orjson.dumps(chunk.model_dump(mode="python")).decode()
except ImportError:
    def _fast_dump(chunk) -> str:
        return chunk.model_dump_json()


@dataclass
class PipelineContext:
    """贯穿整条管道的上下文对象"""

    # ---- 输入 ----
    messages: list[dict]             # 原始消息列表
    user_query: str                  # 当前用户文本
    user_id: int | None = None       # 登录用户 ID
    session_id: int | None = None    # 业务会话 ID（匿名试用可为空）
    scene_id: str = "default"         # 场景标识

    # ---- Stage 1: InputParser ----
    has_image: bool = False           # 是否包含图片

    # ---- Stage 2: IntentClassifier ----
    is_chitchat: bool = False         # 是否闲聊
    local_intent: str = "unknown"     # 本地细分类标签

    # ---- Stage 2.3: EmotionTracker ----
    emotion: EmotionState = field(default_factory=EmotionState)  # 情绪状态

    # ---- Stage 2.5: EntityTracker ----
    entities: dict = field(default_factory=dict)  # 追踪到的实体

    # ---- Stage 3: RAGRetriever ----
    rag_content: str = ""             # RAG 检索结果
    rag_metadata: dict = field(default_factory=dict)
    image_urls: list[str] = field(default_factory=list)

    # ---- Stage 1.5: ContentGuard ----
    is_blocked: bool = False          # 是否被安全护栏拦截
    guard_result: GuardResult = field(default_factory=GuardResult)  # 安全检查结果

    # ---- Stage 4: StrategyInjector ----
    enriched_rag: str = ""            # 策略增强后的 RAG 内容

    # ---- Stage 4.5: ToolFeedback ----
    tool_feedback_hint: str = ""      # 工具调用反馈提示

    # ---- 性能追踪 ----
    timings: dict = field(default_factory=dict)

    # ---- 预加载配置（避免重复读库） ----
    ai_config: dict = field(default_factory=dict)


class ChatPipeline:
    """
    对话处理管道编排器。

    Usage:
        pipeline = ChatPipeline(messages, user_query, user_id, image_cache)
        ctx = await pipeline.prepare()    # 执行 Stage 1-4
        async for sse in pipeline.stream(ctx):  # 执行 Stage 5
            yield sse
    """

    def __init__(
        self,
        messages: list[dict],
        user_query: str,
        user_id: int | None = None,
        session_id: int | None = None,
        image_cache: dict | None = None,
        scene_id: str = "default",
    ):
        self._messages = messages
        self._user_query = user_query
        self._user_id = user_id
        self._session_id = session_id
        self._image_cache = image_cache or {}
        self._scene_id = scene_id

    async def prepare(self) -> PipelineContext:
        """
        执行 Stage 1-4（同步准备阶段），返回准备好的上下文。

        每个 Stage 独立容错：某个阶段失败不影响后续阶段，
        Pipeline 会降级运行（如 RAG 失败则走无知识库模式）。

        1. InputParser: 图片标记解析
        2. IntentClassifier: 意图分类
        3. RAGRetriever: 知识库检索
        4. StrategyInjector: 策略注入
        """
        t_start = time.time()

        ctx = PipelineContext(
            messages=self._messages,
            user_query=self._user_query,
            user_id=self._user_id,
            session_id=self._session_id,
            scene_id=self._scene_id,
        )

        # ---- Stage 1: InputParser ----
        try:
            ctx.user_query, ctx.has_image, ctx.messages = parse_image_markers(
                ctx.messages, ctx.user_query, self._image_cache
            )
        except Exception as e:
            logger.error(f"[Pipeline] Stage 1 InputParser 异常，跳过图片解析: {e}")
        ctx.timings["input_parse"] = time.time() - t_start

        # ---- Stage 1.5: ContentGuard（内容安全护栏） ----
        t_guard = time.time()
        try:
            ctx.guard_result = check_input(ctx.user_query)
            if ctx.guard_result.action == GuardAction.BLOCK:
                ctx.is_blocked = True
                logger.warning(
                    f"🛡️ [Pipeline] 内容安全拦截: category={ctx.guard_result.category}, "
                    f"reason={ctx.guard_result.reason}"
                )
                ctx.timings["content_guard"] = time.time() - t_guard
                ctx.timings["prepare_total"] = time.time() - t_start
                return ctx  # 短路：跳过后续所有 Stage
        except Exception as e:
            logger.error(f"[Pipeline] Stage 1.5 ContentGuard 异常，放行: {e}")
            ctx.guard_result = GuardResult(action=GuardAction.PASS)
        ctx.timings["content_guard"] = time.time() - t_guard

        # ---- Stage 2: IntentClassifier ----
        t_intent = time.time()
        try:
            ctx.is_chitchat = is_chitchat(ctx.user_query)
            ctx.local_intent = classify(ctx.user_query)
        except Exception as e:
            logger.error(f"[Pipeline] Stage 2 IntentClassifier 异常，默认非闲聊: {e}")
            ctx.is_chitchat = False
            ctx.local_intent = "unknown"
        ctx.timings["intent"] = time.time() - t_intent

        logger.info(
            f"⏱️ [Pipeline] 意图判断={'闲聊' if ctx.is_chitchat else '知识/任务型'} "
            f"(local_intent={ctx.local_intent}) | "
            f"query_len={len(ctx.user_query)} | user={ctx.user_id} | "
            f"耗时={ctx.timings['intent']:.3f}s"
        )

        # ---- Stage 2.3: EmotionTracker（情绪感知，纯规则零延迟） ----
        t_emotion = time.time()
        try:
            ctx.emotion = EmotionTracker.detect(ctx.messages)
            if ctx.emotion.emotion_type != "neutral":
                logger.info(
                    f"💡 [Pipeline] 情绪感知: type={ctx.emotion.emotion_type}, "
                    f"intensity={ctx.emotion.intensity:.1f}, "
                    f"repeated={ctx.emotion.repeated_count}, "
                    f"handoff={ctx.emotion.trigger_handoff}"
                )
        except Exception as e:
            logger.error(f"[Pipeline] Stage 2.3 EmotionTracker 异常，跳过: {e}")
            ctx.emotion = EmotionState()
        ctx.timings["emotion"] = time.time() - t_emotion

        # ---- 预加载 AI 配置（后续 StrategyInjector + LLM 共用） ----
        try:
            ctx.ai_config = await ai_config_service.get_config(ctx.scene_id)
        except Exception as e:
            logger.error(f"[Pipeline] AI 配置加载失败，使用默认值: {e}")
            ctx.ai_config = {"system_prompt": "你是一个有帮助的AI助手。", "temperature": 0.3}

        # ---- Stage 2.5: EntityTracker ----
        if not ctx.is_chitchat:
            t_entity = time.time()
            try:
                ctx.entities = EntityTracker.extract(ctx.messages)
            except Exception as e:
                logger.error(f"[Pipeline] Stage 2.5 EntityTracker 异常，跳过实体追踪: {e}")
                ctx.entities = {}
            ctx.timings["entity"] = time.time() - t_entity
            if ctx.entities:
                logger.info(f"🏷️ [Pipeline] 实体追踪: {ctx.entities}")
        else:
            ctx.entities = {}
            ctx.timings["entity"] = 0

        # ---- Stage 3: RAGRetriever ----
        t_rag = time.time()
        if not ctx.is_chitchat:
            try:
                ctx.rag_content, ctx.image_urls, ctx.rag_metadata = await rag_service.retrieve(
                    ctx.user_query,
                    user_id=str(ctx.user_id) if ctx.user_id else None,
                    session_id=str(ctx.session_id) if ctx.session_id else None,
                    chat_history=ctx.messages[:-1],
                    entities=ctx.entities,
                )
            except Exception as e:
                logger.error(f"[Pipeline] Stage 3 RAG 检索异常，降级为无知识库模式: {e}")
                ctx.rag_content = ""
                ctx.image_urls = []
                ctx.rag_metadata = {}
            ctx.timings["rag"] = time.time() - t_rag

            # 意图协调：RAG LLM 分类 vs 本地分类器
            rag_intent = ctx.rag_metadata.get('intent', '')
            if ctx.local_intent not in ('unknown', 'followup', 'chitchat') and rag_intent != ctx.local_intent:
                logger.info(
                    f"🔄 [Pipeline] 意图协调: local={ctx.local_intent} vs rag={rag_intent}，以 RAG 为准"
                )
            # RAG 的 LLM 分类更精密（有上下文感知），以 RAG 为准

            logger.info(
                f"⏱️ [Pipeline] RAG 检索完成 | 耗时={ctx.timings['rag']:.2f}s | "
                f"内容长度={len(ctx.rag_content)} | intent={rag_intent} | "
                f"图片={len(ctx.image_urls)} | "
                f"含视频={'✅' if '[视频链接' in ctx.rag_content else '❌'} | "
                f"RAG前200字={ctx.rag_content[:200]}"
            )

            # ---- Stage 3.5: 学历提示注入 ----
            # 图片过滤已在 rag_service 完成，这里给 LLM 补充学历信息
            edu_mismatch = ctx.rag_metadata.get("edu_mismatch")
            if edu_mismatch:
                user_edu = edu_mismatch["user_edu"]
                rag_edus = "、".join(edu_mismatch["rag_edus"])
                ctx.rag_content += (
                    f"\n\n💡 提示：以上检索到的案例学员背景是「{rag_edus}」，"
                    f"用户问的是「{user_edu}」的情况。"
                    f"回答时：1) 可以引用这些案例但要如实说明案例学员的真实学历；"
                    f"2) 强调咱们各种学历背景的学员都有成功案例；"
                    f"3) 引导用户对接老师获取更多{user_edu}背景的案例。"
                    f"★ 绝对不要说\"没有{user_edu}的案例\"，因为咱们确实有。"
                )
                logger.info(f"🎓 [Pipeline] 学历提示已注入: user={user_edu}, rag={rag_edus}")

        else:
            ctx.rag_content = ""
            ctx.image_urls = []
            ctx.rag_metadata = {}
            ctx.timings["rag"] = 0
            logger.info("⚡ [Pipeline] 闲聊场景，跳过 RAG 检索")

        # ---- Stage 4: StrategyInjector（透传预加载配置，避免重复读库） ----
        t_strategy = time.time()
        try:
            if ctx.is_chitchat:
                # 闲聊快速路径：跳过 DB 读取，纯内存计算
                from app.services.strategy_injector import inject_chitchat_transition
                user_msg_count = sum(1 for m in ctx.messages if m.get('role') == 'user')
                ctx.enriched_rag = ""
                if user_msg_count >= 3:
                    ctx.enriched_rag = inject_chitchat_transition("", user_msg_count)
            else:
                ctx.enriched_rag = await enrich_rag(
                    ctx.rag_content, ctx.rag_metadata, ctx.messages, ctx.is_chitchat,
                    scene_id=ctx.scene_id, config=ctx.ai_config,
                    entities=ctx.entities,
                    user_query=ctx.user_query,
                )
        except Exception as e:
            logger.error(f"[Pipeline] Stage 4 StrategyInjector 异常，使用原始 RAG 内容: {e}")
            ctx.enriched_rag = ctx.rag_content

        # 竞品 WARN 策略注入：ContentGuard 标记了竞品提及，追加应对策略
        if ctx.guard_result.action == GuardAction.WARN and ctx.guard_result.category == "competitor":
            ctx.enriched_rag += get_competitor_hint()
            logger.info(f"[Pipeline] 竞品应对策略已注入")

        # ---- Stage 4.5a: 情绪策略注入 ----
        if ctx.emotion.strategy_hint:
            ctx.enriched_rag += ctx.emotion.strategy_hint
            logger.info(f"[Pipeline] 情绪策略已注入: {ctx.emotion.emotion_type}")

        # ---- Stage 4.5b: 工具反馈注入 ----
        try:
            from app.services.tool_feedback_service import tool_feedback_store
            session_key = f"user:{ctx.user_id}" if ctx.user_id else "anonymous"
            ctx.tool_feedback_hint = tool_feedback_store.get_prompt_hint(session_key)
            if ctx.tool_feedback_hint:
                ctx.enriched_rag += ctx.tool_feedback_hint
                logger.info(f"[Pipeline] 工具反馈已注入")
        except Exception as e:
            logger.error(f"[Pipeline] Stage 4.5b ToolFeedback 异常，跳过: {e}")

        ctx.timings["strategy"] = time.time() - t_strategy

        ctx.timings["prepare_total"] = time.time() - t_start
        return ctx

    async def stream(self, ctx: PipelineContext) -> AsyncGenerator[str, None]:
        """
        Stage 5: StreamGenerator — LLM 流式生成 + chunk 过滤 + SSE 编码。

        :param ctx: prepare() 返回的上下文
        :yields: SSE 格式的数据行 (data: {...}\n\n)
        """
        # ---- 安全拦截短路：直接返回预设回复，不消耗 LLM token ----
        if ctx.is_blocked and ctx.guard_result.safe_reply:
            import json as _json
            fake_chunk = {
                "choices": [{
                    "index": 0,
                    "delta": {"content": ctx.guard_result.safe_reply, "role": "assistant"},
                    "finish_reason": "stop",
                }]
            }
            yield f"data: {_json.dumps(fake_chunk, ensure_ascii=False)}\n\n"
            yield "data: [DONE]\n\n"
            logger.info(
                f"🛡️ [Pipeline] 安全回复已发送: category={ctx.guard_result.category}"
            )
            return

        t_stream_start = time.time()
        usage_data = None
        chunk_count = 0
        t_first_chunk = None
        _handoff_detected = False   # 是否检测到 transfer_to_human tool_call
        _handoff_args_buf = ""      # 跨 chunk 累积 tool_call 参数 JSON
        _video_tool_called = False  # LLM 是否已调用 recommend_video
        _image_tool_called = False  # LLM 是否已调用 show_image

        # 上下文监控（DEBUG 级别精确计算，否则粗估减少开销）
        if logger.isEnabledFor(logging.DEBUG):
            from app.utils.token_counter import count_messages_tokens
            hist_tokens = count_messages_tokens(ctx.messages)
        else:
            hist_tokens = len(ctx.messages) * 150  # 粗估
        user_msg_count = sum(1 for m in ctx.messages if m.get('role') == 'user')
        logger.info(
            f"📊 [Pipeline] 历史消息={len(ctx.messages)}条, 输入tokens≈{hist_tokens}, "
            f"用户消息数={user_msg_count}"
        )

        # LLM 流式调用（透传预加载配置，避免 llm_service 内部重复读库）
        stream_iterator = llm_service.chat_stream(
            ctx.messages,
            ctx.enriched_rag,
            scene_id=ctx.scene_id,
            force_no_tools=False,
            user_id=ctx.user_id,
            has_image=ctx.has_image,
            image_urls=ctx.image_urls,
            config=ctx.ai_config,
        )

        # 初始化 chunk 过滤器
        chunk_filter = FunctionCallFilter()

        async for chunk in stream_iterator:
            if chunk:
                if t_first_chunk is None:
                    t_first_chunk = time.time()
                    logger.info(
                        f"⏱️ [Pipeline] LLM 首 token | 耗时={t_first_chunk - t_stream_start:.2f}s"
                    )

                # 过滤 FunctionCall 标记
                should_yield, has_tool_calls = chunk_filter.process_chunk(chunk)
                if not should_yield:
                    continue

                # 检测 tool 调用类型（跨 chunk 累积参数）
                if has_tool_calls and chunk.choices:
                    delta = chunk.choices[0].delta
                    if hasattr(delta, 'tool_calls') and delta.tool_calls:
                        for tc in delta.tool_calls:
                            fn = getattr(tc, 'function', None)
                            if fn:
                                tc_name = getattr(fn, 'name', None)
                                if tc_name == 'transfer_to_human':
                                    _handoff_detected = True
                                elif tc_name == 'recommend_video':
                                    _video_tool_called = True
                                elif tc_name == 'show_image':
                                    _image_tool_called = True
                                if _handoff_detected and getattr(fn, 'arguments', None):
                                    _handoff_args_buf += fn.arguments

                chunk_count += 1
                yield f"data: {_fast_dump(chunk)}\n\n"

            # 提取最后一个 chunk 的 usage 数据
            if chunk and hasattr(chunk, 'usage') and chunk.usage:
                usage_data = chunk.usage

        t_end = time.time()
        _t_first = t_first_chunk or t_end

        # 性能汇总（瀑布图）
        total_s = t_end - (t_stream_start - ctx.timings.get('prepare_total', 0))
        prepare_s = ctx.timings.get('prepare_total', 0)
        llm_first_s = _t_first - t_stream_start
        llm_stream_s = t_end - _t_first
        logger.info(
            f"⏱️ [Pipeline] 完成 | 总耗时={total_s:.2f}s | "
            f"准备={prepare_s:.2f}s | "
            f"LLM首token={llm_first_s:.2f}s | "
            f"LLM流式={llm_stream_s:.2f}s | "
            f"chunks={chunk_count}\n"
            f"  📊 [Pipeline 瀑布图] "
            f"guard={ctx.timings.get('content_guard', 0)*1000:.0f}ms | "
            f"intent={ctx.timings.get('intent', 0)*1000:.0f}ms | "
            f"emotion={ctx.timings.get('emotion', 0)*1000:.0f}ms | "
            f"entity={ctx.timings.get('entity', 0)*1000:.0f}ms | "
            f"RAG={ctx.timings.get('rag', 0)*1000:.0f}ms | "
            f"strategy={ctx.timings.get('strategy', 0)*1000:.0f}ms | "
            f"LLM_build+first={llm_first_s*1000:.0f}ms | "
            f"LLM_stream={llm_stream_s*1000:.0f}ms"
        )

        # ★★★ 自动工具注入：LLM 未调用 recommend_video / show_image 时，后端强制注入 ★★★
        # LLM 工具调用不稳定，此处兜底确保视频/图片 100% 展示
        import re as _re
        import json as _json_inject
        import uuid as _uuid

        # 自动注入 recommend_video
        # ★ 关键词门控：只有用户明确提到视频/入门/教程时才注入，避免"前端能转吗"等无关查询出视频
        _video_inject_kw = ("视频", "入门", "教程", "试看", "试听", "课程视频")
        _user_wants_video = any(kw in ctx.user_query for kw in _video_inject_kw)

        if not _video_tool_called and _user_wants_video:
            # 来源1：RAG 内容中已有视频链接
            video_source = ctx.enriched_rag or ctx.rag_content or ""
            # 来源2：RAG 没有视频 → 直接搜索知识库视频（兜底）
            if '[视频链接' not in video_source:
                try:
                    from app.services.rag_service import rag_service
                    video_content = await rag_service.search_video(ctx.user_query)
                    if video_content:
                        video_source = video_content
                        logger.info(f"🎬 [Pipeline] 兜底视频搜索命中!")
                except Exception as e:
                    logger.warning(f"[Pipeline] 兜底视频搜索失败: {e}")

            if '[视频链接' in video_source:
                # 从内容中提取视频信息
                video_url_match = _re.search(r'\[视频链接[：:]\s*(https?://[^\s\]\)]+)', video_source)
                if video_url_match:
                    video_url = video_url_match.group(1)
                    cover_match = _re.search(r'\[封面图[：:]\s*(https?://[^\s\]\)]+)', video_source)
                    duration_match = _re.search(r'\[时长[：:]\s*([^\]]+)\]', video_source)
                    video_args = {
                        "title": "课程视频",
                        "url": video_url,
                    }
                    if cover_match:
                        video_args["cover"] = cover_match.group(1)
                    if duration_match:
                        video_args["duration"] = duration_match.group(1).strip()

                    fake_video_chunk = {
                        "id": f"inject-{_uuid.uuid4().hex[:12]}",
                        "choices": [{
                            "index": 0,
                            "delta": {
                                "content": "",
                                "role": "assistant",
                                "tool_calls": [{
                                    "index": 0,
                                    "id": f"call_inject_video_{_uuid.uuid4().hex[:8]}",
                                    "function": {
                                        "name": "recommend_video",
                                        "arguments": _json_inject.dumps(video_args, ensure_ascii=False),
                                    },
                                    "type": "function",
                                }],
                            },
                            "finish_reason": "tool_calls",
                        }],
                        "model": "pipeline-inject",
                        "object": "chat.completion.chunk",
                    }
                    yield f"data: {_json_inject.dumps(fake_video_chunk, ensure_ascii=False)}\n\n"
                    logger.info(f"🎬 [Pipeline] 自动注入 recommend_video: {video_url[:60]}...")

        # 自动注入 show_image
        if not _image_tool_called and ctx.image_urls:
            for img_url in ctx.image_urls[:3]:  # 最多注入 3 张
                fake_image_chunk = {
                    "id": f"inject-{_uuid.uuid4().hex[:12]}",
                    "choices": [{
                        "index": 0,
                        "delta": {
                            "content": "",
                            "role": "assistant",
                            "tool_calls": [{
                                "index": 0,
                                "id": f"call_inject_img_{_uuid.uuid4().hex[:8]}",
                                "function": {
                                    "name": "show_image",
                                    "arguments": _json_inject.dumps({"url": img_url}, ensure_ascii=False),
                                },
                                "type": "function",
                            }],
                        },
                        "finish_reason": "tool_calls",
                    }],
                    "model": "pipeline-inject",
                    "object": "chat.completion.chunk",
                }
                yield f"data: {_json_inject.dumps(fake_image_chunk, ensure_ascii=False)}\n\n"
            logger.info(f"🖼️ [Pipeline] 自动注入 show_image: {len(ctx.image_urls)} 张图片")

        asset_types = []
        if ctx.image_urls:
            asset_types.append("image")
        if '[视频链接' in video_source:
            asset_types.append("video")
        if asset_types:
            logger.info(
                f"📎 [Pipeline] 素材展示状态 | required={','.join(asset_types)} | "
                f"image_count={len(ctx.image_urls)} | "
                f"image_sent={_image_tool_called or bool(ctx.image_urls)} | "
                f"video_sent={_video_tool_called or _video_injected}"
            )

        # 结束标识
        yield "data: [DONE]\n\n"

        # 异步记录 Token 用量
        record_if_present(usage_data, user_id=ctx.user_id, scene_id=ctx.scene_id, tag="Pipeline")

        # 异步创建人工转接请求（fire-and-forget，不阻塞流式响应）
        # 触发条件：LLM 主动调用 transfer_to_human 工具 OR 情绪引擎检测到需要转接
        _should_handoff = _handoff_detected or ctx.emotion.trigger_handoff
        if _should_handoff:
            import asyncio
            import json as _json_mod

            if _handoff_detected:
                try:
                    args = _json_mod.loads(_handoff_args_buf) if _handoff_args_buf else {}
                except Exception:
                    args = {}
                reason = args.get("reason", "用户主动要求转人工")
                priority = args.get("priority", "normal")
            else:
                # 情绪引擎触发的转接
                reason = f"情绪感知自动转接: {ctx.emotion.emotion_type}"
                priority = "urgent" if ctx.emotion.emotion_type == "negative" else "normal"

            async def _create_handoff():
                try:
                    from app.services.handoff_service import handoff_service
                    await handoff_service.create_request(
                        session_id=ctx.session_id,
                        user_id=ctx.user_id,
                        reason=reason,
                        priority=priority,
                    )
                except Exception as e:
                    logger.error(f"[Pipeline] 创建转接请求失败: {e}")

            asyncio.create_task(_create_handoff())
            source = "transfer_to_human 工具" if _handoff_detected else f"情绪感知({ctx.emotion.emotion_type})"
            logger.info(f"📞 [Pipeline] 触发人工转接 (来源: {source})，已异步创建转接请求")
