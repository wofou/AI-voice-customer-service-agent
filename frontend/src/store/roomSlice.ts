import { createSlice, PayloadAction } from '@reduxjs/toolkit';
import type { ChatMessage, SceneConfig, RTCConfig, VideoCard, ImageCard } from '@/types';

export interface RoomState {
  /** 通话计时 */
  time: number;
  /** 房间 ID */
  roomId?: string;
  /** 当前用户信息 */
  localUser: {
    userId?: string;
    username?: string;
    publishAudio?: boolean;
  };
  /** 是否已加入房间 */
  isJoined: boolean;
  /** 当前选择的场景 ID */
  scene: string;
  /** 场景配置映射 */
  sceneConfigMap: Record<string, SceneConfig>;
  /** RTC 配置映射 */
  rtcConfigMap: Record<string, RTCConfig>;
  /** AI 通话是否启用 */
  isAIGCEnable: boolean;
  /** AI 是否正在说话 */
  isAITalking: boolean;
  /** AI 是否正在思考 */
  isAIThinking: boolean;
  /** 用户是否正在说话 */
  isUserTalking: boolean;
  /** 对话记录 */
  msgHistory: ChatMessage[];
  /** 是否显示字幕 */
  isShowSubtitle: boolean;
  /** 自动播放失败的用户列表（浏览器 autoplay 策略） */
  autoPlayFailUsers: string[];
  /** Agent 运行时错误信息 */
  agentError: string | null;
  /** 视频卡片列表（Function Calling 推送） */
  videoCards: VideoCard[];
  /** 图片卡片列表（Function Calling 推送，来自 RAG 知识库） */
  imageCards: ImageCard[];
  /** AI 回答后的推荐问题列表 */
  suggestedQuestions: string[];
  /** 当前会话 ID（用于消息入库） */
  currentSessionId: number | null;
}

const initialState: RoomState = {
  time: -1,
  scene: '',
  sceneConfigMap: {},
  rtcConfigMap: {},
  localUser: {
    publishAudio: false,
  },
  isJoined: false,
  isAIGCEnable: false,
  isAIThinking: false,
  isAITalking: false,
  isUserTalking: false,
  msgHistory: [],
  isShowSubtitle: true,
  autoPlayFailUsers: [],
  agentError: null,
  videoCards: [],
  imageCards: [],
  suggestedQuestions: [],
  currentSessionId: null,
};

export const roomSlice = createSlice({
  name: 'room',
  initialState,
  reducers: {
    /** 加入房间 */
    localJoinRoom(
      state,
      action: PayloadAction<{ roomId: string; user: { userId: string; username: string } }>
    ) {
      state.roomId = action.payload.roomId;
      state.localUser = { ...state.localUser, ...action.payload.user };
      state.isJoined = true;
    },

    /** 离开房间 */
    localLeaveRoom(state) {
      state.roomId = undefined;
      state.time = -1;
      state.localUser = { publishAudio: false };
      state.isJoined = false;
    },

    /** 更新当前场景 */
    updateScene(state, action: PayloadAction<string>) {
      state.scene = action.payload;
    },

    /** 更新场景配置 */
    updateSceneConfig(state, action: PayloadAction<Record<string, SceneConfig>>) {
      state.sceneConfigMap = action.payload;
    },

    /** 更新 RTC 配置 */
    updateRTCConfig(state, action: PayloadAction<Record<string, RTCConfig>>) {
      state.rtcConfigMap = action.payload;
    },

    /** 更新本地用户 */
    updateLocalUser(state, action: PayloadAction<Partial<RoomState['localUser']>>) {
      state.localUser = { ...state.localUser, ...action.payload };
    },

    /** 更新通话时间 */
    updateRoomTime(state, action: PayloadAction<number>) {
      state.time = action.payload;
    },

    /** 更新 AIGC 启用状态 */
    updateAIGCState(state, action: PayloadAction<boolean>) {
      state.isAIGCEnable = action.payload;
    },

    /** 更新 AI 说话状态 */
    updateAITalkState(state, action: PayloadAction<boolean>) {
      state.isAIThinking = false;
      state.isUserTalking = false;
      state.isAITalking = action.payload;
    },

    /** 更新 AI 思考状态 */
    updateAIThinkState(state, action: PayloadAction<boolean>) {
      state.isAIThinking = action.payload;
      state.isUserTalking = false;
    },

    /** 添加历史消息 */
    pushHistoryMsg(
      state,
      action: PayloadAction<{
        text: string;
        user: string;
        paragraph?: boolean;
        definite?: boolean;
        imageUrl?: string;
      }>
    ) {
      const { text, user, paragraph, definite, imageUrl } = action.payload;
      const lastMsg = state.msgHistory[state.msgHistory.length - 1];

      const sceneConfig = state.sceneConfigMap[state.scene];
      const fromBot =
        user !== 'user' && (
          user === sceneConfig?.botName
          || user === 'AiAgent'
          || user.includes('voiceChat_')
        );

      // 用户发送消息时，清空当前推荐问题
      if (!fromBot) {
        state.suggestedQuestions = [];
      }

      const currentSubtitleMode = sceneConfig?.isAvatarScene ? 1 : 0;
      const lastMsgCompleted =
        !lastMsg || (!fromBot || currentSubtitleMode ? lastMsg.paragraph : lastMsg.definite);

      if (!lastMsg || lastMsgCompleted) {
        state.msgHistory.push({ value: text, time: new Date().toISOString(), user, definite, paragraph, imageUrl });
      } else {
        if (fromBot && currentSubtitleMode) {
          lastMsg.value += text;
        } else {
          lastMsg.value = text;
        }
        lastMsg.time = new Date().toISOString();
        lastMsg.paragraph = paragraph;
        lastMsg.definite = definite;
        lastMsg.user = user;
      }
    },

    /** 标记最后一条消息为被打断 */
    setInterruptMsg(state) {
      state.isAITalking = false;
      for (let i = state.msgHistory.length - 1; i >= 0; i--) {
        const msg = state.msgHistory[i];
        if (msg.value) {
          if (!msg.definite) {
            msg.isInterrupted = true;
          }
          break;
        }
      }
    },

    /** 清空消息 */
    clearMessages(state) {
      state.msgHistory = [];
      state.isAITalking = false;
      state.isUserTalking = false;
    },

    /** 清空历史消息 */
    clearHistoryMsg(state) {
      state.msgHistory = [];
    },

    /** 切换字幕显示 */
    toggleSubtitle(state, action: PayloadAction<boolean | undefined>) {
      if (action.payload !== undefined) {
        state.isShowSubtitle = action.payload;
      } else {
        state.isShowSubtitle = !state.isShowSubtitle;
      }
    },

    /** 设置 Agent 运行时错误 */
    setAgentError(state, action: PayloadAction<string>) {
      state.agentError = action.payload;
    },
    /** 清除 Agent 错误 */
    clearAgentError(state) {
      state.agentError = null;
    },

    /** 记录自动播放失败 */
    addAutoPlayFail(state, action: PayloadAction<string>) {
      if (!state.autoPlayFailUsers.includes(action.payload)) {
        state.autoPlayFailUsers.push(action.payload);
      }
    },
    /** 移除自动播放失败记录 */
    removeAutoPlayFail(state, action: PayloadAction<string>) {
      state.autoPlayFailUsers = state.autoPlayFailUsers.filter((u) => u !== action.payload);
    },
    /** 清空自动播放失败 */
    clearAutoPlayFail(state) {
      state.autoPlayFailUsers = [];
    },

    /** 添加视频卡片（Function Calling 推送） */
    pushVideoCard(state, action: PayloadAction<VideoCard>) {
      state.videoCards.push(action.payload);
    },
    /** 清空视频卡片 */
    clearVideoCards(state) {
      state.videoCards = [];
    },

    /** 添加图片卡片（Function Calling 推送，来自 RAG 知识库） */
    pushImageCard(state, action: PayloadAction<ImageCard>) {
      state.imageCards.push(action.payload);
    },
    /** 清空图片卡片 */
    clearImageCards(state) {
      state.imageCards = [];
    },

    /** 设置推荐问题 */
    setSuggestedQuestions(state, action: PayloadAction<string[]>) {
      state.suggestedQuestions = action.payload;
    },
    /** 清空推荐问题 */
    clearSuggestedQuestions(state) {
      state.suggestedQuestions = [];
    },

    /** 设置消息反馈（点赞/踩） */
    setMessageFeedback(state, action: PayloadAction<{ index: number; feedback: 'like' | 'dislike' | null }>) {
      const { index, feedback } = action.payload;
      if (state.msgHistory[index]) {
        state.msgHistory[index].feedback = feedback;
      }
    },

    /** 设置当前会话 ID（用于消息入库） */
    setCurrentSessionId(state, action: PayloadAction<number | null>) {
      state.currentSessionId = action.payload;
    },

    /** 批量加载历史消息（登录后恢复对话） */
    loadHistoryMessages(state, action: PayloadAction<ChatMessage[]>) {
      // 将历史消息插入到 msgHistory 头部（保持时间顺序）
      state.msgHistory = [...action.payload, ...state.msgHistory];
    },

    /** 强制定稿最后一条消息（用于用户打断 AI 时保留当前内容） */
    finalizeLastMessage(state) {
      const lastMsg = state.msgHistory[state.msgHistory.length - 1];
      if (lastMsg && lastMsg.value && (!lastMsg.definite || !lastMsg.paragraph)) {
        lastMsg.definite = true;
        lastMsg.paragraph = true;
      }
    },
  },
});

export const {
  localJoinRoom,
  localLeaveRoom,
  updateScene,
  updateSceneConfig,
  updateRTCConfig,
  updateLocalUser,
  updateRoomTime,
  updateAIGCState,
  updateAITalkState,
  updateAIThinkState,
  pushHistoryMsg,
  setInterruptMsg,
  clearMessages,
  clearHistoryMsg,
  toggleSubtitle,
  setAgentError,
  clearAgentError,
  addAutoPlayFail,
  removeAutoPlayFail,
  clearAutoPlayFail,
  pushVideoCard,
  clearVideoCards,
  pushImageCard,
  clearImageCards,
  setSuggestedQuestions,
  clearSuggestedQuestions,
  setMessageFeedback,
  setCurrentSessionId,
  loadHistoryMessages,
  finalizeLastMessage,
} = roomSlice.actions;

export default roomSlice.reducer;

