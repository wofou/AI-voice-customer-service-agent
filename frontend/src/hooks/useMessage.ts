/**
 * 二进制消息解析 Hook
 * 处理 RTC 收到的 TLV 格式消息（字幕、状态、Function Call）
 *
 * Function Call 流程：
 *   RTC Agent 发送 type='tool' 消息 → handleFunctionCall 解析
 *   → 视频卡片暂存到缓冲区 → AI 说完话（FINISHED）后统一推送到 Redux
 *   → sendUserBinaryMessage(type='func') 返回工具结果
 */

import { useCallback, useRef, type RefObject } from 'react';
import { useDispatch } from 'react-redux';
import { tlv2String, string2tlv } from '@/utils/rtcHelper';
import {
  pushHistoryMsg,
  setInterruptMsg,
  updateAITalkState,
  updateAIThinkState,
  setAgentError,
  pushVideoCard,
  pushImageCard,
  setSuggestedQuestions,
} from '@/store/roomSlice';
import { MessageType, AgentBrief } from '@/types';
import type { VideoCard, ImageCard } from '@/types';
import type { IRTCEngine } from '@volcengine/rtc';
import logger from '@/utils/logger';
import { store } from '@/store';
import { saveChatMessage } from '@/api';

/**
 * @param engineRef RTC 引擎引用（用于 Function Call 返回工具结果）
 */
export function useMessage(engineRef: RefObject<IRTCEngine | null>) {
  const dispatch = useDispatch();

  // 动态获取当前场景的 Bot UserId（替代硬编码 'AiAgent'）
  const getBotUserId = (): string => {
    const state = store.getState();
    const { scene, sceneConfigMap } = state.room;
    return sceneConfigMap[scene]?.botName || 'AiAgent';
  };

  /**
   * 视频卡片缓冲区：Function Call 收到后先暂存，等 AI 说完话再推送到界面
   * 避免视频卡片出现在文字消息之前
   */
  const pendingVideoCards = useRef<VideoCard[]>([]);
  const pendingImageCards = useRef<ImageCard[]>([]);
  const pendingSuggestions = useRef<string[]>([]);
  const flushTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  /** 将缓冲区中的推荐问题推送到 Redux */
  const flushPendingSuggestions = useCallback(() => {
    const questions = pendingSuggestions.current;
    if (questions.length > 0) {
      logger.info('[SuggestedQuestions] flush', questions.length, '个推荐问题');
      dispatch(setSuggestedQuestions([...questions]));
      pendingSuggestions.current = [];
    }
  }, [dispatch]);

  /** 将缓冲区中的视频卡片全部推送到 Redux */
  const flushPendingVideoCards = useCallback(() => {
    // 清除兜底定时器
    if (flushTimerRef.current) {
      clearTimeout(flushTimerRef.current);
      flushTimerRef.current = null;
    }
    // 逐个 push 到 Redux，更新时间戳确保排序在文字消息之后
    const cards = pendingVideoCards.current;
    if (cards.length > 0) {
      logger.info('[VideoCard] flush', cards.length, '张视频卡片');
      const now = new Date().toISOString();
      for (const card of cards) {
        dispatch(pushVideoCard({ ...card, time: now }));
      }
      pendingVideoCards.current = [];
    }
  }, [dispatch]);

  /** 将缓冲区中的图片卡片全部推送到 Redux */
  const flushPendingImageCards = useCallback(() => {
    const cards = pendingImageCards.current;
    if (cards.length > 0) {
      logger.info('[ImageCard] flush', cards.length, '张图片卡片');
      const now = new Date().toISOString();
      for (const card of cards) {
        dispatch(pushImageCard({ ...card, time: now }));
      }
      pendingImageCards.current = [];
    }
  }, [dispatch]);

  /** 处理状态变化消息 */
  const handleBrief = useCallback(
    (parsed: any) => {
      const code = parsed?.Stage?.Code;
      const description = parsed?.Stage?.Description;
      logger.debug('[BRIEF] Stage:', code, description);

      // 处理 errorOccurred (Code=0, Description="errorOccurred")
      if (description === 'errorOccurred') {
        const errorInfo = parsed?.ErrorInfo;
        const reason = errorInfo?.Reason || '未知错误';
        const errorCode = errorInfo?.ErrorCode || '';
        logger.error('[BRIEF] Agent 错误:', errorCode, reason);
        dispatch(setAgentError(`Agent 错误 (${errorCode}): ${reason}`));
        return;
      }

      switch (code) {
        case AgentBrief.THINKING:
          dispatch(updateAIThinkState(true));
          break;
        case AgentBrief.SPEAKING:
          dispatch(updateAITalkState(true));
          break;
        case AgentBrief.FINISHED:
          dispatch(updateAITalkState(false));
          // AI 说完话后，flush 缓冲的视频卡片、图片卡片和推荐问题
          flushPendingVideoCards();
          flushPendingImageCards();
          flushPendingSuggestions();

          // AI 回复入库：收集本轮所有 AI 消息段拼接后保存
          // RTC 字幕系统会将一次 AI 回复拆成多个 paragraph，
          // 需要从最后一条用户消息之后收集全部 AI 消息段
          {
            const state = store.getState();
            const sessionId = state.room.currentSessionId;
            const token = state.auth.token;
            const msgs = state.room.msgHistory;
            if (sessionId && token && msgs.length > 0) {
              // 找到最后一条用户消息的位置
              let lastUserIdx = -1;
              for (let i = msgs.length - 1; i >= 0; i--) {
                if (msgs[i].user === 'user') {
                  lastUserIdx = i;
                  break;
                }
              }
              // 收集该用户消息之后的所有 AI 消息段
              const aiParts: string[] = [];
              for (let i = lastUserIdx + 1; i < msgs.length; i++) {
                const m = msgs[i];
                if (m.user !== 'user' && m.value) {
                  aiParts.push(m.value);
                }
              }
              if (aiParts.length > 0) {
                const fullContent = aiParts.join('\n');
                saveChatMessage({
                  session_id: sessionId,
                  role: 'assistant',
                  content: fullContent,
                }).catch((e) => logger.warn('[Chat] AI 消息入库失败:', e));
              }
            }
          }
          break;
        case AgentBrief.INTERRUPTED:
          dispatch(setInterruptMsg());
          break;
      }
    },
    [dispatch, flushPendingVideoCards, flushPendingImageCards]
  );

  /** 处理字幕消息 */
  const handleSubtitle = useCallback(
    (parsed: any) => {
      const data = parsed?.data?.[0];
      if (data) {
        const { text, definite, userId: user, paragraph } = data;
        dispatch(pushHistoryMsg({ text, user, paragraph, definite }));
      }
    },
    [dispatch]
  );

  /**
   * 处理 Function Call（核心：视频推荐等工具调用）
   *
   * 数据格式（来自 RTC Agent）：
   * {
   *   tool_calls: [{
   *     id: "call_xxx",
   *     function: { name: "recommend_video", arguments: '{"title":"...","url":"..."}' }
   *   }]
   * }
   */
  const handleFunctionCall = useCallback(
    (parsed: any) => {
      logger.info('[Function Call] 收到工具调用:', parsed);

      const toolCalls = parsed?.tool_calls;
      if (!toolCalls || !Array.isArray(toolCalls)) {
        logger.warn('[Function Call] 无 tool_calls 数据');
        return;
      }

      for (const toolCall of toolCalls) {
        const funcName = toolCall?.function?.name;
        const toolCallId = toolCall?.id;

        let funcArgs: Record<string, any> = {};
        try {
          funcArgs = JSON.parse(toolCall?.function?.arguments || '{}');
        } catch {
          logger.warn('[Function Call] arguments 解析失败:', toolCall?.function?.arguments);
        }

        logger.info('[Function Call] name:', funcName, 'id:', toolCallId, 'args:', funcArgs);

        // 默认工具结果
        let toolResult = '已处理';

        switch (funcName) {
          case 'recommend_video': {
            // ★ 防幻觉校验：拒绝 LLM 编造的无效视频 URL
            const videoUrl = funcArgs.url || '';
            if (
              !videoUrl ||
              videoUrl.includes('example.com') ||
              videoUrl.includes('example.org') ||
              !videoUrl.startsWith('http')
            ) {
              logger.warn('[Function Call] 拒绝无效视频 URL（疑似 LLM 幻觉）:', videoUrl);
              toolResult = '视频链接无效，请勿编造视频';
              break;
            }

            // 1. 将视频卡片暂存到缓冲区（等 AI 说完话后再推送到界面）
            const videoCard: VideoCard = {
              title: funcArgs.title || '课程视频',
              url: videoUrl,
              cover: funcArgs.cover,
              duration: funcArgs.duration,
              reason: funcArgs.reason,
              time: new Date().toISOString(),
            };
            pendingVideoCards.current.push(videoCard);
            logger.info('[Function Call] 视频卡片已缓存（等待 AI 说完后推送）:', funcArgs.title);

            // 兜底：3 秒后如果还没收到 FINISHED 事件，也要强制推送（防止卡片/问题丢失）
            if (flushTimerRef.current) clearTimeout(flushTimerRef.current);
            flushTimerRef.current = setTimeout(() => {
              logger.warn('[Function Call] 兜底 flush：超时未收到 FINISHED 事件');
              flushPendingVideoCards();
              flushPendingImageCards();
              flushPendingSuggestions();
            }, 3000);

            toolResult = '视频已成功推送给用户，用户可以在聊天界面中预览和播放';
            break;
          }

          case 'show_image': {
            // ★ RAG 图片展示：校验 URL 有效性后缓存到图片卡片队列
            const imgUrl = funcArgs.url || '';
            if (!imgUrl || !imgUrl.startsWith('http')) {
              logger.warn('[Function Call] 拒绝无效图片 URL:', imgUrl);
              toolResult = '图片链接无效';
              break;
            }

            const imageCard: ImageCard = {
              url: imgUrl,
              title: funcArgs.title || '',
              time: new Date().toISOString(),
            };
            pendingImageCards.current.push(imageCard);
            logger.info('[Function Call] 图片卡片已缓存（等待 AI 说完后推送）:', imgUrl.slice(0, 80));

            // 兆底：3 秒后如果还没收到 FINISHED 事件，也要强制推送
            if (flushTimerRef.current) clearTimeout(flushTimerRef.current);
            flushTimerRef.current = setTimeout(() => {
              logger.warn('[Function Call] 兆底 flush：超时未收到 FINISHED 事件');
              flushPendingVideoCards();
              flushPendingImageCards();
              flushPendingSuggestions();
            }, 3000);

            toolResult = '图片已成功展示给用户';
            break;
          }

          case 'suggest_questions': {
            const questions = funcArgs.questions || [];
            if (Array.isArray(questions) && questions.length > 0) {
              pendingSuggestions.current = questions;
              logger.info('[Function Call] 推荐问题已缓存（等待 AI 说完后推送）:', questions);

              // 兜底检测
              if (flushTimerRef.current) clearTimeout(flushTimerRef.current);
              flushTimerRef.current = setTimeout(() => {
                logger.warn('[Function Call] 兜底 flush：超时未收到 FINISHED 事件');
                flushPendingVideoCards();
                flushPendingImageCards();
                flushPendingSuggestions();
              }, 3000);
            }
            toolResult = '推荐问题已暂存，稍后将展示给用户';
            break;
          }

          default:
            logger.warn('[Function Call] 未知工具:', funcName);
            toolResult = `未知工具: ${funcName}`;
        }

        // 2. 返回工具结果给 RTC Agent（type='func'）
        // 带重试机制：最多重试 3 次，间隔 500ms，防止 Agent 短暂断线导致结果丢失
        const engine = engineRef.current;
        if (engine && toolCallId) {
          const resultPayload = JSON.stringify({
            ToolCallID: toolCallId,
            Content: toolResult,
          });

          const sendWithRetry = (attempt: number) => {
            const currentEngine = engineRef.current;
            if (!currentEngine) {
              logger.warn(`[Function Call] 引擎已释放，放弃发送 (attempt=${attempt})`);
              return;
            }
            try {
              const sendResult = currentEngine.sendUserBinaryMessage(
                getBotUserId(),
                string2tlv(resultPayload, 'func')
              );
              // 处理 Promise 型返回
              if (sendResult && typeof sendResult.catch === 'function') {
                sendResult.catch((err: any) => {
                  if (err?.code === 'USER_MESSAGE_NO_RECEIVER' && attempt < 3) {
                    logger.warn(`[Function Call] Agent 暂不可达，${500}ms 后重试 (attempt=${attempt})`);
                    setTimeout(() => sendWithRetry(attempt + 1), 500);
                  } else if (err?.code === 'USER_MESSAGE_NO_RECEIVER') {
                    logger.warn('[Function Call] Agent 离线，重试耗尽，工具结果丢失');
                  } else {
                    logger.error('[Function Call] 发送工具结果异步失败:', err);
                  }
                });
              }
              if (attempt === 1) {
                logger.info('[Function Call] 工具结果已发送 Agent, ToolCallID:', toolCallId);
              } else {
                logger.info(`[Function Call] 工具结果重试成功 (attempt=${attempt}), ToolCallID:`, toolCallId);
              }
            } catch (err: any) {
              if (err?.code === 'USER_MESSAGE_NO_RECEIVER' && attempt < 3) {
                logger.warn(`[Function Call] Agent 暂不可达（同步），${500}ms 后重试 (attempt=${attempt})`);
                setTimeout(() => sendWithRetry(attempt + 1), 500);
              } else {
                logger.error('[Function Call] 返回工具结果失败:', err);
              }
            }
          };

          sendWithRetry(1);
        } else {
          logger.warn('[Function Call] 无法返回工具结果: engine=', !!engine, 'toolCallId=', toolCallId);
        }
      }
    },
    [dispatch, engineRef]
  );

  /** 消息解析入口 */
  const parser = useCallback(
    (rawBuffer: ArrayBuffer | ArrayBufferLike) => {
      try {
        // 确保是 ArrayBuffer（SDK 可能传 Uint8Array 等类型）
        let buffer: ArrayBuffer;
        if (rawBuffer instanceof ArrayBuffer) {
          buffer = rawBuffer;
        } else if (ArrayBuffer.isView(rawBuffer)) {
          buffer = (rawBuffer as unknown as Uint8Array).buffer as ArrayBuffer;
        } else {
          buffer = rawBuffer as unknown as ArrayBuffer;
        }

        logger.debug('[Parser] 收到消息, byteLength:', buffer.byteLength,
          'raw bytes:', Array.from(new Uint8Array(buffer, 0, Math.min(12, buffer.byteLength))));

        const { type, value } = tlv2String(buffer);
        const parsed = JSON.parse(value);
        logger.debug('[Parser] 解析成功, type:', type, 'parsed:', parsed);

        switch (type) {
          case MessageType.BRIEF:
            logger.debug('[Parser] -> handleBrief');
            handleBrief(parsed);
            break;
          case MessageType.SUBTITLE:
            logger.debug('[Parser] -> handleSubtitle');
            handleSubtitle(parsed);
            break;
          case MessageType.FUNCTION_CALL:
            logger.debug('[Parser] -> handleFunctionCall');
            handleFunctionCall(parsed);
            break;
          default:
            logger.debug('[Parser] 未处理的消息类型:', type, '(内容:', value.slice(0, 100), ')');
        }
      } catch (err) {
        logger.error('[Parser] 消息解析失败:', err, 'rawBuffer:', rawBuffer);
      }
    },
    [handleBrief, handleSubtitle, handleFunctionCall]
  );

  return { parser };
}
