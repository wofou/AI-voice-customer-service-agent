/**
 * AI Agent 控制 Hook
 * 负责启动/停止 AI 语音对话
 * 支持多用户隔离：从 Redux 读取动态 RoomId/UserId/TaskId 并传给后端
 */

import { useCallback, useRef } from 'react';
import { useSelector, useDispatch } from 'react-redux';
import type { RootState } from '@/store';
import { updateAIGCState, clearMessages } from '@/store/roomSlice';
import Apis from '@/api';
import logger from '@/utils/logger';

export function useAgent() {
  const dispatch = useDispatch();
  const room = useSelector((state: RootState) => state.room);
  const { scene, rtcConfigMap, isAIGCEnable } = room;
  const enabledRef = useRef(false);

  /** 获取当前场景的 RTC 动态配置 */
  const getRtcConfig = useCallback(() => {
    return rtcConfigMap[scene] || {};
  }, [scene, rtcConfigMap]);

  /** 启动 Agent（始终先 stop 再 start，防止残留会话阻止启动） */
  const startAgent = useCallback(async (sessionId?: number | string | null) => {
    const config = getRtcConfig();
    const { RoomId, UserId, TaskId } = config;

    try {
      // 先停止可能的残留 Agent
      logger.info('[Agent] 先停止可能的残留 Agent...');
      try {
        await Apis.stopVoiceChat({ SceneID: scene, RoomId, TaskId });
        logger.info('[Agent] StopVoiceChat 完成');
      } catch (stopErr) {
        logger.debug('[Agent] StopVoiceChat 忽略错误（可能无残留会话）:', stopErr);
      }
      dispatch(clearMessages());

      // 短暂等待确保 stop 生效
      await new Promise((r) => setTimeout(r, 300));

      // 启动新会话，传入动态 ID
      logger.info('[Agent] 调用 StartVoiceChat, Room:', RoomId, 'User:', UserId, 'Task:', TaskId);
      const result = await Apis.startVoiceChat({
        SceneID: scene,
        RoomId,
        UserId,
        TaskId,
        SessionID: sessionId || undefined,
      });
      logger.info('[Agent] StartVoiceChat 返回:', result);
      enabledRef.current = true;
      dispatch(updateAIGCState(true));
      logger.info('[Agent] Agent 启动成功');
    } catch (err) {
      logger.error('[Agent] Agent 启动失败:', err);
      throw err;
    }
  }, [scene, getRtcConfig, dispatch]);

  /** 停止 Agent（传入动态 ID） */
  const stopAgent = useCallback(async () => {
    const config = getRtcConfig();
    const { RoomId, TaskId } = config;

    try {
      logger.info('[Agent] 调用 StopVoiceChat, Room:', RoomId, 'Task:', TaskId);
      await Apis.stopVoiceChat({ SceneID: scene, RoomId, TaskId });
      logger.info('[Agent] StopVoiceChat 成功');
    } catch (err) {
      logger.debug('[Agent] StopVoiceChat 错误（可忽略）:', err);
    }
    enabledRef.current = false;
    dispatch(updateAIGCState(false));
  }, [scene, getRtcConfig, dispatch]);

  /** 重启 Agent */
  const restartAgent = useCallback(async () => {
    await stopAgent();
    await startAgent();
  }, [startAgent, stopAgent]);

  return {
    isAgentRunning: isAIGCEnable,
    startAgent,
    stopAgent,
    restartAgent,
  };
}
