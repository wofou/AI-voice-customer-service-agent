/**
 * RTC 引擎管理 Hook
 * 负责引擎创建、进房、离房、事件注册
 *
 * 设计原则：
 *   - 进房时不自动开启麦克风，麦克风由用户手动开启
 *   - enableMic() 在首次调用时请求权限，授权后开启采集
 *   - 处理浏览器 autoplay 策略，确保 AI 音频可播放
 */

import { useRef, useCallback } from 'react';
import { useSelector, useDispatch } from 'react-redux';
import VERTC, {
  MediaType,
  RoomProfileType,
  type IRTCEngine,
} from '@volcengine/rtc';
import RTCAIAnsExtension from '@volcengine/rtc/extension-ainr';
import type { RootState } from '@/store';
import {
  localJoinRoom,
  localLeaveRoom,
  updateAIGCState,
  updateLocalUser,
  clearMessages,
  clearHistoryMsg,
  addAutoPlayFail,
  removeAutoPlayFail,
  clearAutoPlayFail,
} from '@/store/roomSlice';
import {
  updateMediaInputs,
  updateSelectedDevice,
  setDevicePermissions,
} from '@/store/deviceSlice';
import { useMessage } from './useMessage';
import logger from '@/utils/logger';

export function useRtc(onError?: (code: string | number) => void) {
  const dispatch = useDispatch();
  const engineRef = useRef<IRTCEngine | null>(null);
  /** 防止重复进房 */
  const joiningRef = useRef(false);
  /** 麦克风是否已初始化（权限已获取） */
  const micInitedRef = useRef(false);

  const room = useSelector((state: RootState) => state.room);
  const { scene, rtcConfigMap, isJoined } = room;
  const { parser } = useMessage(engineRef);

  /** 获取当前 RTC 配置 */
  const getRtcConfig = useCallback(() => {
    return rtcConfigMap[scene] || {};
  }, [scene, rtcConfigMap]);

  /** 创建引擎 */
  const createEngine = useCallback(async (appId: string) => {
    logger.info('[RTC] createEngine, appId:', appId);
    const engine = VERTC.createEngine(appId);
    try {
      const aiAns = new RTCAIAnsExtension();
      await engine.registerExtension(aiAns);
      aiAns.enable();
      logger.info('[RTC] AI 降噪已启用');
    } catch (err) {
      logger.warn('[RTC] AI 降噪不可用（不影响使用）:', (err as Error).message);
    }
    engineRef.current = engine;
    return engine;
  }, []);

  /** 注册事件（含 autoplay 处理） */
  const bindEvents = useCallback(
    (engine: IRTCEngine) => {
      logger.debug('[RTC] bindEvents: 开始注册事件监听');

      // 二进制消息（字幕 / 状态）
      engine.on(VERTC.events.onRoomBinaryMessageReceived, (e: { userId: string; message: ArrayBuffer }) => {
        logger.debug('[RTC] onRoomBinaryMessageReceived from:', e.userId, 'size:', e.message.byteLength);
        parser(e.message);
      });

      // 错误事件
      engine.on(VERTC.events.onError, (e: { errorCode: any }) => {
        const code = e?.errorCode;
        logger.error('[RTC] onError:', code);
        const isTokenError =
          code === -1004 ||
          String(code).toLowerCase().includes('token');
        if (isTokenError) {
          logger.error('[RTC] Token 无效，请检查后端 .env 中的 RTC_APP_ID / RTC_APP_KEY 配置');
        }
        onError?.(code);
      });

      // 用户加入
      engine.on(VERTC.events.onUserJoined, (e: any) => {
        logger.debug('[RTC] onUserJoined:', e.userInfo?.userId);
      });

      // 用户离开
      engine.on(VERTC.events.onUserLeave, (e: any) => {
        const userId = e.userInfo?.userId;
        logger.debug('[RTC] onUserLeave:', userId);
        if (userId) dispatch(removeAutoPlayFail(userId));
      });

      // 用户发布流
      engine.on(VERTC.events.onUserPublishStream, (e: any) => {
        logger.debug('[RTC] onUserPublishStream:', e.userId, 'mediaType:', e.mediaType);
      });

      // 用户取消发布流
      engine.on(VERTC.events.onUserUnpublishStream, (e: any) => {
        logger.debug('[RTC] onUserUnpublishStream:', e.userId);
      });

      // ====== 浏览器自动播放策略处理 ======
      engine.on(VERTC.events.onAutoplayFailed, (e: any) => {
        const userId = e?.userId;
        logger.warn('[RTC] onAutoplayFailed:', userId, e?.kind);
        if (userId) dispatch(addAutoPlayFail(userId));
      });

      engine.on(VERTC.events.onPlayerEvent, (e: any) => {
        const { userId, rawEvent } = e || {};
        logger.debug('[RTC] onPlayerEvent:', userId, rawEvent?.type);
        if (rawEvent?.type === 'playing' && userId) {
          dispatch(removeAutoPlayFail(userId));
        }
      });

      logger.debug('[RTC] bindEvents: 事件注册完成');
    },
    [parser, onError, dispatch]
  );

  /** 恢复被 autoplay 策略阻止的音频（用户点击后调用） */
  const resumeAudioPlayback = useCallback(() => {
    const engine = engineRef.current;
    if (engine && typeof (engine as any).play === 'function') {
      (engine as any).play();
    }
    if (typeof (VERTC as any).play === 'function') {
      (VERTC as any).play();
    }
    dispatch(clearAutoPlayFail());
  }, [dispatch]);

  /** 加入房间（不自动开启麦克风） */
  const joinRoom = useCallback(async (): Promise<boolean> => {
    logger.info('[RTC] joinRoom called, joiningRef:', joiningRef.current, 'engineRef:', !!engineRef.current);

    if (joiningRef.current || engineRef.current) {
      logger.warn('[RTC] 已在进房流程中，忽略重复调用');
      return false;
    }

    const config = getRtcConfig();
    logger.info('[RTC] joinRoom config:', {
      AppId: config.AppId,
      RoomId: config.RoomId,
      UserId: config.UserId,
      Token: config.Token ? `${config.Token.substring(0, 20)}...` : 'MISSING',
    });

    if (!config.AppId || !config.Token) {
      logger.error('[RTC] 配置不完整! AppId:', config.AppId, 'Token:', !!config.Token);
      return false;
    }

    const isSupported = await VERTC.isSupported();
    if (!isSupported) {
      logger.error('[RTC] 当前浏览器不支持 RTC');
      return false;
    }

    joiningRef.current = true;

    try {
      const engine = await createEngine(config.AppId);
      bindEvents(engine);

      logger.info('[RTC] 开始 joinRoom...');
      await engine.joinRoom(
        config.Token,
        config.RoomId,
        {
          userId: config.UserId,
          extraInfo: JSON.stringify({
            call_scene: 'RTC-AIGC',
            user_name: config.UserId,
            user_id: config.UserId,
          }),
        },
        {
          isAutoPublish: true,
          isAutoSubscribeAudio: true,
          roomProfileType: RoomProfileType.chat,
        }
      );

      logger.info('[RTC] joinRoom 成功!');

      dispatch(
        localJoinRoom({
          roomId: config.RoomId,
          user: { userId: config.UserId, username: config.UserId },
        })
      );
      dispatch(updateAIGCState(false));
      dispatch(updateLocalUser({ publishAudio: false }));

      return true;
    } catch (err) {
      logger.error('[RTC] joinRoom 异常:', err);
      if (engineRef.current) {
        try { VERTC.destroyEngine(engineRef.current); } catch { }
        engineRef.current = null;
      }
      return false;
    } finally {
      joiningRef.current = false;
    }
  }, [createEngine, bindEvents, getRtcConfig, dispatch]);

  /**
   * 开启麦克风（首次调用时请求权限）
   * @returns 'granted' | 'denied' | 'error'
   */
  const enableMic = useCallback(async (): Promise<'granted' | 'denied' | 'error'> => {
    const engine = engineRef.current;
    if (!engine) return 'error';

    // 首次：请求权限 & 枚举设备
    if (!micInitedRef.current) {
      try {
        const permission = await VERTC.enableDevices({ video: false, audio: true });
        dispatch(setDevicePermissions({ audio: permission.audio, video: false }));

        if (!permission.audio) {
          logger.warn('麦克风权限被拒绝');
          return 'denied';
        }

        const inputs = await VERTC.enumerateAudioCaptureDevices();
        const outputs = await VERTC.enumerateAudioPlaybackDevices();
        const audioInputs = inputs.filter((d) => d.deviceId && d.kind === 'audioinput');
        const audioOutputs = outputs.filter((d) => d.deviceId && d.kind === 'audiooutput');

        dispatch(updateMediaInputs({ audioInputs, audioOutputs }));
        if (audioInputs[0]) {
          dispatch(updateSelectedDevice({ selectedMicrophone: audioInputs[0].deviceId }));
        }

        micInitedRef.current = true;
      } catch (err) {
        logger.error('麦克风权限请求异常:', err);
        return 'denied';
      }
    }

    // 开启采集 & 发布
    try {
      // 核心修复：强制开启强效回声消除(AEC)、降噪(ANS)和自动增益(AGC)
      // 防止手机扬声器播放的 AI 声音被麦克风重新录入导致"自我打断"
      engine.setAudioCaptureConfig({
        echoCancellation: true,
        noiseSuppression: true,
        autoGainControl: true,
      });

      await engine.startAudioCapture();
      engine.publishStream(MediaType.AUDIO);
      dispatch(updateLocalUser({ publishAudio: true }));
      return 'granted';
    } catch (err) {
      logger.error('麦克风开启失败:', err);
      return 'error';
    }
  }, [dispatch]);

  /** 关闭麦克风（不释放权限，可再次开启） */
  const disableMic = useCallback(async () => {
    const engine = engineRef.current;
    if (!engine) return;
    try {
      await engine.stopAudioCapture();
      engine.unpublishStream(MediaType.AUDIO);
    } catch { }
    dispatch(updateLocalUser({ publishAudio: false }));
  }, [dispatch]);

  /** 离开房间 */
  const leaveRoom = useCallback(async () => {
    logger.info('[RTC] leaveRoom');
    const engine = engineRef.current;
    if (engine) {
      try { await engine.stopAudioCapture(); } catch { }
      try { engine.leaveRoom(); } catch { }
      try { VERTC.destroyEngine(engine); } catch { }
      engineRef.current = null;
    }
    joiningRef.current = false;
    micInitedRef.current = false;
    dispatch(clearHistoryMsg());
    dispatch(clearMessages());
    dispatch(localLeaveRoom());
    dispatch(updateAIGCState(false));
    dispatch(updateLocalUser({ publishAudio: false }));
    dispatch(clearAutoPlayFail());
  }, [dispatch]);

  return {
    engineRef,
    isJoined,
    joinRoom,
    leaveRoom,
    enableMic,
    disableMic,
    resumeAudioPlayback,
    getRtcConfig,
  };
}
