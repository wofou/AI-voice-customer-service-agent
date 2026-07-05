/** 设备类型 */
export enum DeviceType {
  Camera = 'camera',
  Microphone = 'microphone',
}

/** 场景配置 */
export interface SceneConfig {
  id: string;
  icon?: string;
  name?: string;
  botName: string;
  isVision: boolean;
  isScreenMode: boolean;
  isInterruptMode: boolean;
  isAvatarScene: boolean;
  avatarBgUrl: string;
}

/** RTC 配置 */
export interface RTCConfig {
  AppId: string;
  RoomId: string;
  UserId: string;
  Token: string;
  /** 动态生成的任务 ID，用于多用户隔离 */
  TaskId?: string;
}

/** 场景数据 (后端返回) */
export interface SceneData {
  scene: SceneConfig;
  rtc: RTCConfig;
  VoiceChat?: Record<string, any>;
}

/** 视频卡片数据（Function Calling 推送） */
export interface VideoCard {
  title: string;
  url: string;
  cover?: string;
  duration?: string;
  reason?: string;
  /** 插入时间（用于在消息流中排序） */
  time: string;
}

/** 图片卡片数据（Function Calling 推送，来自 RAG 知识库） */
export interface ImageCard {
  url: string;
  title?: string;
  /** 插入时间（用于在消息流中排序） */
  time: string;
}

/** 对话消息 */
export interface ChatMessage {
  value: string;
  time: string;
  user: string;
  /** 图片消息 Base64 (仅展示用) */
  imageUrl?: string;
  /** 段落结束标识 */
  paragraph?: boolean;
  /** 语句确定标识 */
  definite?: boolean;
  /** 是否被打断 */
  isInterrupted?: boolean;
  /** 用户反馈：点赞/踩 */
  feedback?: 'like' | 'dislike' | null;
  /** AI 回答后的推荐问题（可选） */
  suggestedQuestions?: string[];
}

/** Agent 状态 */
export enum AgentBrief {
  UNKNOWN = 0,
  LISTENING = 1,
  THINKING = 2,
  SPEAKING = 3,
  INTERRUPTED = 4,
  FINISHED = 5,
}

/** 二进制消息类型 */
export enum MessageType {
  BRIEF = 'conv',
  SUBTITLE = 'subv',
  FUNCTION_CALL = 'tool',
}

/** 指令类型 */
export enum Command {
  INTERRUPT = 'interrupt',
  EXTERNAL_TEXT_TO_SPEECH = 'ExternalTextToSpeech',
  EXTERNAL_TEXT_TO_LLM = 'ExternalTextToLLM',
}

/** 打断优先级 */
export enum InterruptPriority {
  NONE = 0,
  HIGH = 1,
  MEDIUM = 2,
  LOW = 3,
}
