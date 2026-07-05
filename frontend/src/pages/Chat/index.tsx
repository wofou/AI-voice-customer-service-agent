/**
 * 对话页面 - 核心交互界面
 *
 * 流程说明（与原项目一致）：
 *   1. 进入页面 → 自动 joinRoom + startAgent
 *   2. AI 通过 WelcomeMessage 主动说第一句话（TTS 音频 + 字幕）
 *   3. 用户可以选择：开启麦克风语音回复 / 后续文字输入
 *   4. 麦克风是可选功能，默认关闭
 */

import { useEffect, useLayoutEffect, useRef, useState, useCallback } from 'react';
import Apis from '@/api';
import { interruptAI } from '@/api';
import { useNavigate } from 'react-router-dom';
import { useSelector, useDispatch } from 'react-redux';
import { Toast, Dialog } from 'antd-mobile';
import type { RootState, AppDispatch } from '@/store';
import { updateRoomTime, pushHistoryMsg, clearVideoCards, clearImageCards, clearMessages, toggleSubtitle, setCurrentSessionId, loadHistoryMessages, finalizeLastMessage } from '@/store/roomSlice';
import { savePreferences } from '@/store/preferenceSlice';
import VERTC from '@volcengine/rtc';
import { useRtc } from '@/hooks/useRtc';
import { useAgent } from '@/hooks/useAgent';
import { useSessionTimeout } from '@/hooks/useSessionTimeout';
import { useReconnect } from '@/hooks/useReconnect';
import { formatDuration } from '@/utils';
import { tlv2String, string2tlv } from '@/utils/rtcHelper';
import { useTranslation } from 'react-i18next';
import ChatMessages from '@/components/ChatMessages';
import SuggestedQuestions from '@/components/SuggestedQuestions';
import LoginGate from '@/components/LoginGate';
import AiStatus from '@/components/AiStatus';
import { incrementChatRound } from '@/store/authSlice';
import logger from '@/utils/logger';
import styles from './index.module.less';

// ====== Icon Components (SVG) ======
const MicIcon = () => (
  <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z" />
    <path d="M19 10v2a7 7 0 0 1-14 0v-2" />
    <line x1="12" y1="19" x2="12" y2="23" />
    <line x1="8" y1="23" x2="16" y2="23" />
  </svg>
);

const ShareIcon = () => (
  <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <path d="M4 12v8a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-8" />
    <polyline points="16 6 12 2 8 6" />
    <line x1="12" y1="2" x2="12" y2="15" />
  </svg>
);

const HangupIcon = () => (
  <svg width="24" height="24" viewBox="0 0 24 24" fill="currentColor">
    <path d="M22.5 15.5c-1.2 0-2.4-.2-3.5-.6-.3-.1-.7 0-1 .2l-2.2 2.2c-2.8-1.4-5.1-3.8-6.6-6.6l2.2-2.2c.3-.3.4-.7.2-1-.3-1.1-.5-2.3-.5-3.5 0-.5-.4-1-1-1H4c-.5 0-1 .4-1 1C3 13 11 21 21 21c.5 0 1-.4 1-1v-3.5c0-.6-.4-1-1-1z" transform="rotate(135 12 12)" />
  </svg>
);

const ImageIcon = () => (
  <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <rect x="3" y="3" width="18" height="18" rx="2" ry="2" />
    <circle cx="8.5" cy="8.5" r="1.5" />
    <polyline points="21 15 16 10 5 21" />
  </svg>
);

const SubtitleIcon = () => (
  <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
    <path d="M8 10h8" />
    <path d="M8 14h5" />
  </svg>
);

export default function Chat() {
  const navigate = useNavigate();
  const dispatch = useDispatch<AppDispatch>();
  const { t } = useTranslation();
  
  // 订阅权限和用户偏好状态
  const auth = useSelector((state: RootState) => state.auth);
  const isLogin = !!auth.token;
  const userPref = useSelector((state: RootState) => state.preference);

  // 初始化：应用用户的偏好字幕状态
  useEffect(() => {
    dispatch(toggleSubtitle(userPref.showSubtitle));
  }, [dispatch, userPref.showSubtitle]);
  const room = useSelector((state: RootState) => state.room);
  const {
    scene, sceneConfigMap, rtcConfigMap, isAIGCEnable,
    isAITalking, isAIThinking, msgHistory,
    autoPlayFailUsers, agentError, suggestedQuestions,
    currentSessionId,
  } = room;
  const { token, isLoginGateVisible } = auth;
  const sceneConfig = sceneConfigMap[scene];
  const rtcConfig = rtcConfigMap[scene] || {};

  const [connecting, setConnecting] = useState(true);
  const [connectError, setConnectError] = useState<string | null>(null);
  const [micOn, setMicOn] = useState(false);
  const [micLoading, setMicLoading] = useState(false);
  const [textInput, setTextInput] = useState('');
  const [sendingText, setSendingText] = useState(false);
  const [sharing, setSharing] = useState(false);
  const [interrupting, setInterrupting] = useState(false);
  
  // 图片上传相关状态
  const [selectedImageBase64, setSelectedImageBase64] = useState<string | null>(null);
  const [isUploadingImage, setIsUploadingImage] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const [isInitializing, setIsInitializing] = useState(true); // 控制初始化期间隐藏历史消息
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const startTimeRef = useRef<number>(0);
  const initedRef = useRef(false);
  const sessionIdRef = useRef<number | null>(null);
  const containerRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  // ====== 转人工轮询状态 ======
  const [handoffActive, setHandoffActive] = useState(false);
  const handoffPollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  // 解决移动端软键盘遮挡问题：监听 visualViewport 变化
  useEffect(() => {
    const handleViewportResize = () => {
      if (window.visualViewport && containerRef.current) {
        // 将容器高度强行绑定为 visualViewport 高度
        containerRef.current.style.height = `${window.visualViewport.height}px`;
        window.scrollTo(0, 0);
      }
    };
    
    if (window.visualViewport) {
       window.visualViewport.addEventListener('resize', handleViewportResize);
       // 初始触发一次
       handleViewportResize();
    }
    
    return () => {
       if (window.visualViewport) {
           window.visualViewport.removeEventListener('resize', handleViewportResize);
       }
    };
  }, []);

  // ★ 在浏览器绘制前同步清空旧消息，杜绝闪现
  useLayoutEffect(() => {
    dispatch(clearMessages());
    dispatch(clearVideoCards());
    dispatch(clearImageCards());
  }, [dispatch]);

  /** AI 是否已就绪（收到第一条消息 = AI 已经说话） */
  const isAIReady = msgHistory.length > 0;
  /** 是否有音频被 autoplay 策略阻止 */
  const hasAutoPlayFail = autoPlayFailUsers.length > 0;

  /** RTC 错误回调 */
  const handleRtcError = useCallback((code: string | number) => {
    const msg = String(code).toLowerCase().includes('token')
      ? `Token 无效 (${code})，请检查后端 .env 配置`
      : `RTC 错误 (${code})`;
    setConnectError(msg);
    setConnecting(false);
    if (timerRef.current) clearInterval(timerRef.current);
  }, []);

  const { joinRoom, leaveRoom, enableMic, disableMic, resumeAudioPlayback } = useRtc(handleRtcError);
  const { startAgent, stopAgent, isAgentRunning } = useAgent();

  /** #15 会话超时自动断开（5分钟无操作） */
  useSessionTimeout({
    timeoutMs: 10 * 60 * 1000,
    onTimeout: async () => {
      Toast.show({ content: '长时间未操作，已自动断开', icon: 'fail', duration: 3000 });
      if (timerRef.current) clearInterval(timerRef.current);
      // 结束会话触发 CRM 分析
      if (sessionIdRef.current) {
        Apis.endChatSession(sessionIdRef.current).catch(() => {});
      }
      await stopAgent();
      await leaveRoom();
      navigate('/', { replace: true });
    },
    enabled: !connecting && !connectError,
    isAIActive: isAITalking || isAIThinking,
  });

  /** #17 网络断线自动重连 */
  const { networkStatus } = useReconnect({
    onReconnect: async () => {
      try {
        const joined = await joinRoom();
        if (joined) {
          await startAgent(sessionIdRef.current);
          return true;
        }
        return false;
      } catch {
        return false;
      }
    },
    onGiveUp: () => {
      Toast.show({ content: '网络连接失败，请检查网络后重试', icon: 'fail', duration: 5000 });
    },
    enabled: !connecting,
  });

  /** 页面关闭 / 刷新时通过 sendBeacon 停止 Agent */
  useEffect(() => {
    const handleBeforeUnload = () => {
      // 用 sendBeacon 确保在页面关闭前发出 stop 请求
      const url = '/ark-h5/proxy?Action=StopVoiceChat&Version=2024-12-01';
      const body = JSON.stringify({
        SceneID: scene,
        RoomId: rtcConfig.RoomId,
        TaskId: rtcConfig.TaskId,
      });
      navigator.sendBeacon(url, body);
      // 同时发出结束会话请求（触发 CRM 分析）
      if (sessionIdRef.current) {
        navigator.sendBeacon(
          `/ark-h5/api/chat/sessions/${sessionIdRef.current}/end`,
          new Blob([JSON.stringify({})], { type: 'application/json' })
        );
      }
    };
    window.addEventListener('beforeunload', handleBeforeUnload);
    return () => window.removeEventListener('beforeunload', handleBeforeUnload);
  }, [scene, rtcConfig]);

  /**
   * 自动进房并启动 Agent
   * AI 会通过 WelcomeMessage 主动说第一句话
   */
  useEffect(() => {
    if (!scene || !sceneConfig) {
      navigate('/', { replace: true });
      return;
    }
    if (initedRef.current) return;
    initedRef.current = true;

    const init = async () => {
      logger.info('[Chat] init: 开始初始化, scene:', scene);
      setConnecting(true);
      setConnectError(null);

      // TLV 自测（仅开发环境）
      if (import.meta.env.DEV) {
        try {
          const testJson = '{"test":"hello"}';
          const encoded = string2tlv(testJson, 'conv');
          const decoded = tlv2String(encoded);
          logger.debug('[TLV TEST] encode/decode:', decoded.type === 'conv' ? 'PASS' : 'FAIL',
            'type:', decoded.type, 'value:', decoded.value);
        } catch (e) {
          logger.error('[TLV TEST] FAIL:', e);
        }
      }

      // 1. 加入房间（订阅 AI 音频）
      logger.info('[Chat] init: 调用 joinRoom...');
      const joined = await joinRoom();
      logger.info('[Chat] init: joinRoom 结果:', joined);
      if (!joined) {
        setConnectError('加入房间失败，请检查配置');
        setConnecting(false);
        return;
      }

      // ========== 对话历史持久化：创建会话 + 加载历史 ==========
      const savedToken = localStorage.getItem('auth_token');
      if (savedToken) {
        try {
          // 创建新的数据库会话
          const sessionRes: any = await Apis.createChatSession(scene, rtcConfig.RoomId || '');
          if (sessionRes?.success && sessionRes?.data?.session_id) {
            const sid = sessionRes.data.session_id;
            sessionIdRef.current = sid;
            dispatch(setCurrentSessionId(sid));
            logger.info('[Chat] 已创建 DB 会话:', sid);
          } else {
            logger.warn('[Chat] 创建 DB 会话失败:', sessionRes);
          }

          // 加载用户最近的历史消息（最近一个已结束的会话）
          const historyRes: any = await Apis.getChatSessions(1, 5);
          if (historyRes?.success && historyRes?.data?.items?.length > 0) {
            // 找到最近一个有消息的已结束会话
            const recentSessions = historyRes.data.items.filter(
              (s: any) => s.message_count > 0 && s.id !== sessionIdRef.current
            );
            if (recentSessions.length > 0) {
              const lastSession = recentSessions[0];
              const msgRes: any = await Apis.getSessionMessages(lastSession.id);
              if (msgRes?.success && msgRes?.data?.messages?.length > 0) {
                // 将历史消息转换为 ChatMessage 格式并加载到 Redux
                const historyMsgs = msgRes.data.messages.map((m: any) => ({
                  value: m.content,
                  time: m.created_at,
                  user: m.role === 'user' ? 'user' : (sceneConfig?.botName || 'AI'),
                  definite: true,
                  paragraph: true,
                }));
                dispatch(loadHistoryMessages(historyMsgs));
                logger.info('[Chat] 已加载历史消息:', historyMsgs.length, '条');
              }
            }
          }
        } catch (err) {
          logger.warn('[Chat] 加载历史消息失败（不影响聊天）:', err);
        }
      }
      // ========================================================

      // 2. 枚举音频设备（与原项目一致，给 RTC 服务器时间完成用户注册）
      logger.debug('[Chat] init: 枚举设备...');
      try {
        const inputs = await VERTC.enumerateAudioCaptureDevices();
        const outputs = await VERTC.enumerateAudioPlaybackDevices();
        logger.debug('[Chat] init: 设备枚举完成, 输入:', inputs.length, '输出:', outputs.length);
      } catch (e) {
        logger.warn('[Chat] init: 设备枚举失败(不影响使用):', e);
      }

      // 额外等待确保 RTC 服务器注册完成
      await new Promise((r) => setTimeout(r, 500));

      // 3. 启动 Agent → AI 说第一句话（WelcomeMessage）
      logger.info('[Chat] init: 调用 startAgent...');
      try {
        await startAgent(sessionIdRef.current);
        logger.info('[Chat] init: startAgent 成功');
      } catch (err) {
        logger.error('[Chat] init: startAgent 失败:', err);
        Toast.show({ content: 'AI 启动失败，请重试', icon: 'fail', duration: 3000 });
      }

      // 4. 开始计时
      startTimeRef.current = Date.now();
      timerRef.current = setInterval(() => {
        dispatch(updateRoomTime(Math.floor((Date.now() - startTimeRef.current) / 1000)));
      }, 1000);

      setConnecting(false);
      setIsInitializing(false); // 初始化完成，可以展示对话列表了
      logger.info('[Chat] init: 初始化完成，等待 AI 消息...');
    };

    init();

    return () => {
      if (timerRef.current) clearInterval(timerRef.current);
      // 页面卸载时清理：停止 Agent + 离开房间 + 清空视频卡片
      stopAgent().catch(() => { });
      leaveRoom().catch(() => { });
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // ====== 转人工消息轮询 ======
  // 监听 AI 消息，检测到"转接"关键词后启动轮询
  useEffect(() => {
    if (!isLogin) return;
    const lastMsg = msgHistory[msgHistory.length - 1];
    if (lastMsg && lastMsg.user !== 'user' && lastMsg.value) {
      const text = lastMsg.value;
      if ((text.includes('转接') || text.includes('转给') || text.includes('人工客服')) && !handoffActive) {
        logger.info('[Chat] 检测到转人工，启动客服消息轮询');
        setHandoffActive(true);
      }
    }
  }, [msgHistory, isLogin, handoffActive]);

  useEffect(() => {
    if (!handoffActive) return;

    // 启动 3 秒轮询
    handoffPollRef.current = setInterval(async () => {
      try {
        const res = await Apis.pollHandoff();
        if (res.status === 'message' && res.messages) {
          // 把客服消息追加到对话历史
          for (const msg of res.messages) {
            dispatch(pushHistoryMsg({
              text: `👩‍💼 客服: ${msg.content}`,
              user: sceneConfig?.botName || 'AI',
              paragraph: true,
              definite: true,
            }));
          }
          logger.info('[Chat] 收到客服消息:', res.messages.length, '条');
        } else if (res.status === 'inactive') {
          // handoff 已结束
          logger.info('[Chat] 转人工已结束，停止轮询');
          setHandoffActive(false);
        }
        // 'waiting' / 'error' 状态继续等待
      } catch (e) {
        logger.warn('[Chat] handoff 轮询异常:', e);
      }
    }, 3000);

    return () => {
      if (handoffPollRef.current) {
        clearInterval(handoffPollRef.current);
        handoffPollRef.current = null;
      }
    };
  }, [handoffActive, dispatch, sceneConfig]);

  /** 挂断 */
  const handleHangup = useCallback(async () => {
    if (timerRef.current) clearInterval(timerRef.current);
    // 结束会话触发 CRM 分析
    if (sessionIdRef.current) {
      Apis.endChatSession(sessionIdRef.current).catch((e) =>
        logger.warn('[Chat] endChatSession 失败:', e)
      );
    }
    await stopAgent();
    await leaveRoom();
    navigate('/', { replace: true });
  }, [stopAgent, leaveRoom, navigate]);

  /** 切换麦克风（点击时请求权限） */
  const handleToggleMic = useCallback(async () => {
    if (micLoading) return;

    if (micOn) {
      await disableMic();
      setMicOn(false);
      Toast.show({ content: '麦克风已关闭' });
      return;
    }

    setMicLoading(true);
    const result = await enableMic();
    setMicLoading(false);

    if (result === 'granted') {
      setMicOn(true);
      Toast.show({ content: '麦克风已开启，可以语音对话了', icon: 'success' });
    } else if (result === 'denied') {
      Toast.show({
        content: '麦克风权限被拒绝，您可以使用文字输入与 AI 对话',
        duration: 4000,
      });
    } else {
      Toast.show({ content: '麦克风开启失败', icon: 'fail' });
    }
  }, [micOn, micLoading, enableMic, disableMic]);

  /** 处理 autoplay 恢复（用户点击激活音频） */
  const handleResumeAudio = useCallback(() => {
    resumeAudioPlayback();
    Toast.show({ content: 'AI 语音已恢复' });
  }, [resumeAudioPlayback]);

  /** 触发图片选择 */
  const handleImageClick = useCallback(() => {
    fileInputRef.current?.click();
  }, []);

  /** 处理图片选择并转Base64 */
  const handleImageChange = useCallback((e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    if (!file.type.startsWith('image/')) {
      Toast.show({ content: '只能上传图片类型' });
      return;
    }
    if (file.size > 10 * 1024 * 1024) {
      Toast.show({ content: '图片过大，不能超过10MB' });
      return;
    }

    const reader = new FileReader();
    reader.onload = (event) => {
      const base64Str = event.target?.result as string;
      if (base64Str) {
        setSelectedImageBase64(base64Str); // 存入完整 Base64（含前缀）用于预览
      }
    };
    reader.readAsDataURL(file);
    // 选完后清空 input value 支持重复选同张图
    e.target.value = '';
  }, []);

  /** 移除已选图片 */
  const handleRemoveImage = useCallback(() => {
    setSelectedImageBase64(null);
  }, []);

  /** 发送文本消息（支持图片） */
  const handleSendText = useCallback(async (customText?: string | React.MouseEvent | React.KeyboardEvent) => {
    const text = typeof customText === 'string' ? customText.trim() : textInput.trim();
    if (!text && !selectedImageBase64) return;
    if (sendingText || isUploadingImage) return;

    // 发送时失去焦点，收起软键盘
    inputRef.current?.blur();

    // 前端安全校验：长度限制
    if (text.length > 2000) {
      Toast.show({ content: '消息过长，请缩短后重试' });
      return;
    }

    const currentImage = selectedImageBase64;
    // 立即清空状态
    if (typeof customText !== 'string') {
      setTextInput('');
    }
    setSelectedImageBase64(null);
    setSendingText(true);

    // 强制定稿最后一条 AI 消息（防止打断 AI 时字幕丢失）
    dispatch(finalizeLastMessage());

    // 将用户消息添加到对话历史（本地即时显示图片预览）
    const userId = sceneConfig?.botName ? 'user' : 'Huoshan01';
    dispatch(pushHistoryMsg({
      text: text || '请分析这张图片',
      user: userId,
      paragraph: true,
      definite: true,
      imageUrl: currentImage || undefined,
    }));

    try {
      let finalSendText = text;

      // ====== 双步走：有图片先传图暂存 ======
      if (currentImage) {
        setIsUploadingImage(true);
        const base64Data = currentImage.split(',')[1];
        const uploadRes: any = await Apis.uploadImage(base64Data);
        setIsUploadingImage(false);

        if (uploadRes?.success && uploadRes?.data?.image_id) {
          // 构建带标记的特殊文本："[img:img_xxxx] 用户的问题"
          finalSendText = `[img:${uploadRes.data.image_id}] ${text || '请分析这张图片'}`;
        } else {
          Toast.show({ content: uploadRes?.error || '图片上传失败', icon: 'fail' });
          setSendingText(false);
          return; // 终止发送
        }
      }

      await Apis.sendText(finalSendText, rtcConfig.RoomId, rtcConfig.TaskId);
      logger.info('[Chat] 消息发送成功:', finalSendText);

      // 消息入库（异步，不阻塞发信）
      const currentToken = localStorage.getItem('auth_token');
      if (currentToken && sessionIdRef.current) {
        Apis.saveChatMessage({
          session_id: sessionIdRef.current,
          role: 'user',
          content: text || '【图片信息】', // 数据库只需存用户文字表述
        }).catch((e) => logger.warn('[Chat] 用户消息入库失败:', e));
      }

      // 游客对话轮次 +1（发送成功后计数）
      if (!token) {
        dispatch(incrementChatRound());
      }
    } catch (err) {
      logger.error('[Chat] 发送失败:', err);
      Toast.show({ content: '发送失败，请重试', icon: 'fail' });
    } finally {
      setSendingText(false);
      setIsUploadingImage(false);
    }
  }, [textInput, selectedImageBase64, sendingText, isUploadingImage, sceneConfig, rtcConfig, dispatch, token]);

  /** 停止 AI 回答（打断） */
  const handleInterrupt = useCallback(async () => {
    if (interrupting) return;
    setInterrupting(true);
    try {
      await interruptAI({
        room_id: rtcConfig.RoomId || 'ChatRoom01',
        task_id: rtcConfig.TaskId || 'ChatTask01',
      });
      // 定稿当前消息，防止字幕丢失
      dispatch(finalizeLastMessage());
      Toast.show({ content: '已停止回答', duration: 1000 });
    } catch (err) {
      logger.warn('[Chat] 打断失败:', err);
    } finally {
      setInterrupting(false);
    }
  }, [interrupting, rtcConfig, dispatch]);

  /** 处理输入框键盘事件（Enter 发送） */
  const handleInputKeyDown = useCallback((e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSendText();
    }
  }, [handleSendText]);

  /** 输入框获取焦点时滚动试图，防止被软键盘折叠遮挡 */
  const handleInputFocus = useCallback(() => {
    setTimeout(() => {
        window.scrollTo(0, 0);
    }, 100);
  }, []);

  /** 错误详情弹窗 */
  const handleErrorBack = useCallback(async () => {
    const confirmed = await Dialog.confirm({
      content: connectError,
      confirmText: t('common.confirm'),
      cancelText: t('common.cancel'),
    });
    if (confirmed) {
      await leaveRoom();
      navigate('/', { replace: true });
    }
  }, [connectError, leaveRoom, navigate]);

  /** 分享当前对话 */
  const handleShare = useCallback(async () => {
    if (!sessionIdRef.current || sharing) {
      if (!sessionIdRef.current) Toast.show({ content: '会话还未生成，请先发送消息' });
      return;
    }
    
    // 游客不可分享
    if (!token) {
       Toast.show({ content: '游客暂不支持分享会话，请前往"我的"页面登录' });
       return;
    }
    
    try {
        setSharing(true);
        const res: any = await Apis.shareSession(sessionIdRef.current);
        if (res?.success && res.data?.share_url) {
            const fullUrl = `${window.location.origin}${res.data.share_url}`;
            Dialog.confirm({
                title: t('common.shareTitle', '对话已分享'),
                content: (
                   <div style={{ wordBreak: 'break-all', fontSize: '13px', marginTop: 10 }}>
                       {fullUrl}
                   </div>
                ),
                confirmText: t('common.copyLink', '复制链接'),
                cancelText: t('common.cancel'),
                onConfirm: async () => {
                    try {
                        await navigator.clipboard.writeText(fullUrl);
                        Toast.show({ content: t('common.copySuccess'), icon: 'success' });
                    } catch (e) {
                        Toast.show({ content: t('common.copyFail'), icon: 'fail' });
                    }
                }
            });
        } else {
            Toast.show({ content: res?.error || t('common.error'), icon: 'fail' });
        }
    } catch (err) {
        Toast.show({ content: t('common.error'), icon: 'fail' });
    } finally {
        setSharing(false);
    }
  }, [sharing, token]);

  /** AI 状态文案 */
  const getStatusText = () => {
    if (connecting) return t('chat.connecting');
    if (isAITalking) return t('chat.talking');
    if (isAIThinking) return t('chat.thinking');
    if (micOn) return t('chat.listening');
    return t('chat.ready');
  };

  return (
    <div className={styles.container} ref={containerRef}>
      {/* 自动播放被阻止提示（覆盖层） */}
      {hasAutoPlayFail && (
        <div className={styles.autoPlayOverlay} onClick={handleResumeAudio}>
          <div className={styles.autoPlayCard}>
            <span className={styles.autoPlayIcon}>🔊</span>
            <p className={styles.autoPlayText}>点击此处播放 AI助手 语音</p>
            <p className={styles.autoPlayHint}>浏览器已阻止自动播放音频</p>
          </div>
        </div>
      )}

      {/* 顶部状态栏 */}
      <div className={styles.topBar} style={{ position: 'relative' }}>
        <div className={styles.sceneInfo} style={{ display: 'flex', justifyContent: 'center', width: '100%' }}>
          <span className={styles.sceneName}>{sceneConfig?.name || t('chat.title')}</span>
          <div style={{ position: 'absolute', right: '16px', top: '50%', transform: 'translateY(-50%)', display: 'flex', alignItems: 'center', gap: '12px' }}>
            {room.time >= 0 && (
              <span className={styles.duration}>{formatDuration(room.time)}</span>
            )}
            <div className={styles.shareBtn} onClick={handleShare} style={{ padding: '4px' }}>
               <ShareIcon />
            </div>
          </div>
        </div>
      </div>

      {/* AI 头像 & 状态（内聚包含波形/文字指示器） */}
      <div className={styles.aiAreaWrapper}>
        <div className={styles.aiArea}>
          <AiStatus
            icon={sceneConfig?.icon}
            name={sceneConfig?.name || 'AI助手'}
            isTalking={isAITalking}
            isThinking={isAIThinking}
            isConnecting={connecting || (!isAIReady && !connectError && !agentError)}
            isError={!!connectError || !!agentError}
            text={getStatusText()}
          />
        </div>

        {/* 错误提示框移到胶囊下方，避免撑破 Flex 横向布局 */}
        {connectError && (
          <div className={styles.errorBlock} onClick={handleErrorBack}>
            <span className={styles.errorMsg}>{connectError}</span>
            <span className={styles.errorBack}>点击查看详情</span>
          </div>
        )}
        {agentError && !connectError && (
          <div className={styles.errorBlock} onClick={handleHangup}>
            <span className={styles.errorMsg}>{agentError}</span>
            <span className={styles.errorBack}>请检查 ASR/TTS 配置后重试</span>
          </div>
        )}
      </div>

      {/* 对话字幕区 */}
      <div className={styles.chatArea}>
        {!isInitializing && !connectError && <ChatMessages />}
      </div>

      {/* 底部操作栏 */}
      <div className={styles.bottomBar}>
        {/* 登录引导 */}
        <LoginGate visible={isLoginGateVisible} />

        {/* 推荐问题气泡 */}
        <SuggestedQuestions
          questions={suggestedQuestions}
          onSelect={handleSendText}
          disabled={connecting || !!connectError || !isAgentRunning || sendingText || isLoginGateVisible}
        />

        {/* 隐藏的图片输入框 */}
        <input
          type="file"
          accept="image/*"
          ref={fileInputRef}
          style={{ display: 'none' }}
          onChange={handleImageChange}
        />

        {/* 文字与图片输入区 */}
        <div className={styles.inputContainer}>
          {/* 图片预览浮层 */}
          {selectedImageBase64 && (
            <div className={styles.imagePreviewPanel}>
              <div className={styles.imagePreviewWrapper}>
                <img src={selectedImageBase64} alt="Preview" className={styles.previewImage} />
                <button className={styles.removeImageBtn} onClick={handleRemoveImage}>✕</button>
              </div>
            </div>
          )}

          <div className={styles.inputRow}>
            {/* 选图按钮 */}
            <button
              className={styles.imageBtn}
              onClick={handleImageClick}
              disabled={connecting || !!connectError || !isAgentRunning || isLoginGateVisible}
              title="发送图片"
            >
              <ImageIcon />
            </button>
            <input
                className={styles.textInput}
                ref={inputRef}
                type="text"
                value={textInput}
                onChange={(e) => setTextInput(e.target.value)}
                onKeyDown={handleInputKeyDown}
                onFocus={handleInputFocus}
                placeholder={t('chat.inputPlaceholder')}
                disabled={connecting || !!connectError || !isAgentRunning}
              />
            <button
              className={styles.sendBtn}
              onClick={(isAITalking || isAIThinking) ? handleInterrupt : handleSendText}
              disabled={
                (isAITalking || isAIThinking)
                  ? interrupting
                  : ((!textInput.trim() && !selectedImageBase64) || sendingText || isUploadingImage || connecting || !!connectError || !isAgentRunning || isLoginGateVisible)
              }
              title={(isAITalking || isAIThinking) ? '停止回答' : '发送'}
            >
              {(isAITalking || isAIThinking) ? (
                interrupting ? '⏳' : '⏹'
              ) : (
                (sendingText || isUploadingImage) ? '⏳' : '➤'
              )}
            </button>
          </div>
        </div>

        {/* 操作按钮 */}
        <div className={styles.actionRow}>
          {/* 麦克风开关 */}
          <button
            className={`${styles.actionBtn} ${micOn ? styles.micActive : styles.micInactive}`}
            onClick={handleToggleMic}
            disabled={connecting || !!connectError}
          >
            <span className={styles.btnIcon}>
              {micLoading ? '⏳' : <MicIcon />}
            </span>
            <span className={styles.btnLabel}>
              {micOn ? '语音开' : '语音关'}
            </span>
          </button>

          {/* 挂断 */}
          <button className={`${styles.actionBtn} ${styles.hangup}`} onClick={handleHangup}>
            <span className={styles.btnIcon}>
              <HangupIcon />
            </span>
            <span className={styles.btnLabel}>结束</span>
          </button>

          {/* 字幕开关 */}
          <button
            className={`${styles.actionBtn} ${room.isShowSubtitle ? '' : styles.subtitleOff}`}
            onClick={() => {
              const nextState = !room.isShowSubtitle;
              dispatch(toggleSubtitle(nextState));
              if (isLogin) {
                dispatch(savePreferences({ showSubtitle: nextState }));
              }
              Toast.show({
                content: nextState ? '字幕已开启' : '字幕已关闭',
              });
            }}
          >
            <span className={styles.btnIcon}>
              <SubtitleIcon />
            </span>
            <span className={styles.btnLabel}>字幕</span>
          </button>
        </div>
      </div>
    </div>
  );
}
