/**
 * 对话字幕列表组件
 * 支持文本消息 + 视频卡片 + 图片卡片穿插显示（按时间排序）
 * 自动滚动：新消息/流式追加时自动滚到底部，用户手动上滚时暂停自动滚动
 */

import { useEffect, useRef, useMemo, useCallback, useState } from 'react';
import { useSelector, useDispatch } from 'react-redux';
import { Toast } from 'antd-mobile';
import type { RootState } from '@/store';
import { setMessageFeedback } from '@/store/roomSlice';
import { submitFeedback, reportToolFeedback } from '@/api';
import type { VideoCard as VideoCardType, ImageCard as ImageCardType } from '@/types';
import VideoCard from '@/components/VideoCard';
import MarkdownRenderer from '@/components/MarkdownRenderer';
import dayjs from 'dayjs';
import styles from './index.module.less';

/** 统一时间线项 */
type TimelineItem =
  | { kind: 'msg'; idx: number; time: string }
  | { kind: 'video'; data: VideoCardType; idx: number; time: string }
  | { kind: 'image'; data: ImageCardType; idx: number; time: string };

export default function ChatMessages() {
  const dispatch = useDispatch();
  const { msgHistory, sceneConfigMap, scene, isShowSubtitle, videoCards, imageCards } = useSelector(
    (state: RootState) => state.room
  );
  const { user } = useSelector((state: RootState) => state.auth);
  const scrollRef = useRef<HTMLDivElement>(null);
  const bottomRef = useRef<HTMLDivElement>(null);
  /** 是否允许自动滚动（用户手动上滚时暂停） */
  const shouldAutoScroll = useRef(true);
  const sceneConfig = sceneConfigMap[scene];
  /** 记录刚复制成功的消息索引，用于显示短暂的 ✓ 反馈 */
  const [copiedIdx, setCopiedIdx] = useState<number | null>(null);
  /** 全屏查看的图片 URL */
  const [viewingImage, setViewingImage] = useState<string | null>(null);

  /** 复制消息文本到剪贴板 */
  const handleCopy = useCallback(async (text: string, idx: number) => {
    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(text);
      } else {
        const textarea = document.createElement('textarea');
        textarea.value = text;
        textarea.style.cssText = 'position:fixed;left:-9999px;top:-9999px;opacity:0';
        document.body.appendChild(textarea);
        textarea.select();
        document.execCommand('copy');
        document.body.removeChild(textarea);
      }
      setCopiedIdx(idx);
      Toast.show({ content: '已复制', duration: 1200 });
      setTimeout(() => setCopiedIdx(null), 1500);
    } catch {
      Toast.show({ content: '复制失败', icon: 'fail' });
    }
  }, []);

  /** 提交反馈（点赞/踩） */
  const handleFeedback = useCallback((msgIdx: number, fb: 'like' | 'dislike') => {
    const msg = msgHistory[msgIdx];
    if (!msg) return;

    const newFb = msg.feedback === fb ? null : fb;
    dispatch(setMessageFeedback({ index: msgIdx, feedback: newFb }));

    if (newFb) {
      let userQuery = '';
      for (let i = msgIdx - 1; i >= 0; i--) {
        const prev = msgHistory[i];
        if (prev.user !== msg.user) {
          userQuery = prev.value || '';
          break;
        }
      }
      submitFeedback({
        message_text: msg.value || '',
        feedback: newFb,
        user_query: userQuery,
      }).catch(() => { });
      Toast.show({ content: newFb === 'like' ? '感谢反馈 👍' : '感谢反馈 👎', duration: 1000 });
    }
  }, [msgHistory, dispatch]);

  /** 合并消息和视频卡片，按时间排序 */
  const timeline = useMemo<TimelineItem[]>(() => {
    const items: TimelineItem[] = [];

    msgHistory.forEach((msg, idx) => {
      items.push({ kind: 'msg', idx, time: msg.time });
    });

    videoCards.forEach((video, idx) => {
      items.push({ kind: 'video', data: video, idx, time: video.time });
    });

    imageCards.forEach((image, idx) => {
      items.push({ kind: 'image', data: image, idx, time: image.time });
    });

    items.sort((a, b) => {
      const diff = new Date(a.time).getTime() - new Date(b.time).getTime();
      if (diff !== 0) return diff;
      return a.kind === 'msg' ? -1 : 1;
    });

    return items;
  }, [msgHistory, videoCards, imageCards]);

  /** 检测用户是否滚动到底部附近 */
  const handleScroll = useCallback(() => {
    const el = scrollRef.current;
    if (!el) return;
    const distanceFromBottom = el.scrollHeight - el.scrollTop - el.clientHeight;
    shouldAutoScroll.current = distanceFromBottom < 80;
  }, []);

  /**
   * 自动滚动到底部
   */
  useEffect(() => {
    if (shouldAutoScroll.current && bottomRef.current) {
      bottomRef.current.scrollIntoView({ behavior: 'smooth' });
    }
  }, [msgHistory, videoCards, imageCards]);

  if (!isShowSubtitle) return null;

  if (!msgHistory.length && !videoCards.length) {
    return (
      <div className={styles.empty}>
        <p>对话将在这里显示</p>
      </div>
    );
  }

  return (
    <div className={styles.list} ref={scrollRef} onScroll={handleScroll}>
      {timeline.map((item, i) => {
        if (item.kind === 'video') {
          return (
            <div key={`video-${item.idx}`} className={`${styles.msgItem} ${styles.bot}`}>
              <div className={styles.avatarContainer}>
                {sceneConfig?.icon ? (
                  <img src={sceneConfig.icon} alt="AI" className={styles.avatarImg} />
                ) : (
                  <div className={styles.avatarPlaceholder}>🤖</div>
                )}
              </div>
              <div className={styles.msgContent}>
                <div className={styles.role}>
                  <span className={styles.name}>AI助手</span>
                  <span className={styles.time}>{dayjs(item.time).format('HH:mm')}</span>
                </div>
                <VideoCard {...item.data} />
              </div>
            </div>
          );
        }

        // 图片卡片（来自 RAG 知识库）
        if (item.kind === 'image') {
          return (
            <div key={`image-${item.idx}`} className={`${styles.msgItem} ${styles.bot}`}>
              <div className={styles.avatarContainer}>
                {sceneConfig?.icon ? (
                  <img src={sceneConfig.icon} alt="AI" className={styles.avatarImg} />
                ) : (
                  <div className={styles.avatarPlaceholder}>🤖</div>
                )}
              </div>
              <div className={styles.msgContent}>
                <div className={styles.role}>
                  <span className={styles.name}>AI助手</span>
                  <span className={styles.time}>{dayjs(item.time).format('HH:mm')}</span>
                </div>
                <div
                  className={styles.bubble}
                  onClick={() => setViewingImage(item.data.url)}
                  style={{ cursor: 'pointer', padding: 0, overflow: 'hidden' }}
                >
                  <img
                    src={item.data.url}
                    alt={item.data.title || '知识库图片'}
                    style={{
                      display: 'block',
                      maxWidth: '100%',
                      maxHeight: '280px',
                      objectFit: 'contain',
                      borderRadius: '14px',
                    }}
                    onError={(e) => {
                      e.currentTarget.style.display = 'none';
                      // 上报图片加载失败
                      reportToolFeedback({
                        tool_name: 'show_image',
                        tool_args: { url: item.data.url, title: item.data.title },
                        status: 'failed',
                        error_msg: '图片加载失败',
                      }).catch(() => {});
                    }}
                  />
                  {item.data.title && (
                    <div style={{
                      padding: '6px 12px',
                      fontSize: '12px',
                      color: 'rgba(255,255,255,0.5)',
                      textAlign: 'center',
                    }}>
                      {item.data.title}
                    </div>
                  )}
                </div>
              </div>
            </div>
          );
        }

        // 文本消息
        const msg = msgHistory[item.idx];
        if (!msg) return null;

        const isBot =
          msg.user !== 'user' && (
            msg.user === sceneConfig?.botName
            || msg.user === 'AiAgent'
            || msg.user?.includes('voiceChat_')
          );

        return (
          <div
            key={`msg-${item.idx}`}
            className={`${styles.msgItem} ${isBot ? styles.bot : styles.user}`}
          >
            <div className={styles.avatarContainer}>
              {isBot ? (
                sceneConfig?.icon ? (
                  <img src={sceneConfig.icon} alt="AI" className={styles.avatarImg} />
                ) : (
                  <div className={styles.avatarPlaceholder}>🤖</div>
                )
              ) : (
                user?.avatar_url ? (
                  <img src={user.avatar_url} alt="我" className={styles.avatarImg} />
                ) : (
                  <div className={styles.avatarPlaceholder}>{user ? '👤' : '👻'}</div>
                )
              )}
            </div>

            <div className={styles.msgContent}>
              <div className={styles.role}>
                <span className={styles.name}>{isBot ? 'AI助手' : '我'}</span>
                <span className={styles.time}>{dayjs(item.time).format('HH:mm')}</span>
              </div>
              <div
                className={`${styles.bubble} ${msg.isInterrupted ? styles.interrupted : ''}`}
              >
                {msg.imageUrl && (
                  <img
                    src={msg.imageUrl}
                    alt="发送的图片"
                    className={styles.uploadedImage}
                    onClick={() => {
                      // 简单的大图查看（在新窗口打开 Base64 数据）
                      const w = window.open('about:blank');
                      if (w) w.document.write(`<img src="${msg.imageUrl}" style="max-width: 100%; display: block; margin: 0 auto;"/>`);
                    }}
                  />
                )}
                {isBot ? (
                  <MarkdownRenderer content={msg.value || ''} />
                ) : msg.value === '【图片信息】' ? (
                  <div className={styles.imagePlaceholderMsg}>
                    <span className={styles.imageIcon}>
                      <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                        <rect x="3" y="3" width="18" height="18" rx="2" ry="2" />
                        <circle cx="8.5" cy="8.5" r="1.5" />
                        <polyline points="21 15 16 10 5 21" />
                      </svg>
                    </span>
                    <span>图片信息</span>
                  </div>
                ) : (
                  msg.value
                )}
                {msg.isInterrupted && <span className={styles.interruptTag}>[已打断]</span>}
              </div>
              {/* 操作按钮行：复制 + 反馈 */}
              {msg.value && (
                <div className={styles.actionBar}>
                  <button
                    className={styles.copyBtn}
                    onClick={() => handleCopy(msg.value || '', item.idx)}
                    title="复制消息"
                  >
                    {copiedIdx === item.idx ? '✓' : '📋'}
                  </button>
                  {isBot && (
                    <>
                      <button
                        className={`${styles.feedbackBtn} ${msg.feedback === 'like' ? styles.feedbackActive : ''}`}
                        onClick={() => handleFeedback(item.idx, 'like')}
                        title="点赞"
                      >
                        👍
                      </button>
                      <button
                        className={`${styles.feedbackBtn} ${msg.feedback === 'dislike' ? styles.feedbackActive : ''}`}
                        onClick={() => handleFeedback(item.idx, 'dislike')}
                        title="点踩"
                      >
                        👎
                      </button>
                    </>
                  )}
                </div>
              )}
            </div>
          </div>
        );
      })}
      {/* 滚动锚点：始终在列表最底部 */}
      <div ref={bottomRef} />

      {/* 全屏图片查看弹层 */}
      {viewingImage && (
        <div
          style={{
            position: 'fixed',
            top: 0, left: 0, right: 0, bottom: 0,
            zIndex: 9999,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            backgroundColor: 'rgba(0,0,0,0.85)',
            backdropFilter: 'blur(8px)',
          }}
          onClick={() => setViewingImage(null)}
        >
          <img
            src={viewingImage}
            alt="查看大图"
            style={{
              maxWidth: '92vw',
              maxHeight: '85vh',
              objectFit: 'contain',
              borderRadius: '8px',
              boxShadow: '0 8px 32px rgba(0,0,0,0.5)',
            }}
            onClick={(e) => e.stopPropagation()}
          />
          <button
            style={{
              position: 'absolute',
              top: '16px', right: '16px',
              marginTop: 'env(safe-area-inset-top, 0px)',
              width: '36px', height: '36px',
              border: 'none',
              borderRadius: '50%',
              backgroundColor: 'rgba(255,255,255,0.15)',
              color: '#fff',
              fontSize: '18px',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              cursor: 'pointer',
            }}
            onClick={() => setViewingImage(null)}
          >
            ✕
          </button>
        </div>
      )}
    </div>
  );
}
