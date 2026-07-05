/**
 * 视频预览卡片组件
 * 用于展示 AI 通过 Function Calling 推送的视频
 *
 * 反馈闭环：
 *   - 视频加载失败 → 上报 status=failed
 *   - 用户点击播放 → 上报 status=clicked
 */

import React, { useState, useRef, useCallback } from 'react';
import { reportToolFeedback } from '@/api';
import styles from './index.module.less';

interface Props {
  title: string;
  url: string;
  cover?: string;
  duration?: string;
  reason?: string;
}

const VideoCard: React.FC<Props> = ({ title, url, cover, duration, reason }) => {
  const [playing, setPlaying] = useState(false);
  const [loadError, setLoadError] = useState(false);
  const videoRef = useRef<HTMLVideoElement>(null);
  /** 防止重复上报 */
  const reportedRef = useRef(false);

  /** 上报工具反馈（fire-and-forget，不阻塞 UI） */
  const report = useCallback(
    (status: 'clicked' | 'failed' | 'ignored', errorMsg?: string) => {
      if (reportedRef.current && status === 'failed') return; // 失败只上报一次
      if (status === 'failed') reportedRef.current = true;
      reportToolFeedback({
        tool_name: 'recommend_video',
        tool_args: { title, url },
        status,
        error_msg: errorMsg,
      }).catch(() => {});
    },
    [title, url]
  );

  const handlePlay = () => {
    setPlaying(true);
    // 上报用户点击播放
    report('clicked');
    setTimeout(() => {
      videoRef.current?.play().catch(() => {
        // autoplay 被阻止时忽略，用户可点击 controls 播放
      });
    }, 100);
  };

  /** video 加载失败回调 */
  const handleVideoError = useCallback(() => {
    setLoadError(true);
    report('failed', '视频加载失败');
  }, [report]);

  return (
    <div className={styles.videoCard}>
      {loadError ? (
        /* 视频加载失败的降级展示 */
        <div className={styles.errorWrap}>
          <span className={styles.errorIcon}>⚠️</span>
          <span className={styles.errorText}>视频暂时无法播放</span>
        </div>
      ) : !playing ? (
        <div className={styles.coverWrap} onClick={handlePlay}>
          {cover ? (
            <img src={cover} alt={title} className={styles.cover} />
          ) : (
            <div className={styles.placeholderCover}>
              <span className={styles.playIcon}>▶</span>
            </div>
          )}
          {duration && <span className={styles.duration}>{duration}</span>}
          {!cover && <span className={styles.clickHint}>点击播放</span>}
        </div>
      ) : (
        <video
          ref={videoRef}
          src={url}
          controls
          playsInline
          className={styles.player}
          onError={handleVideoError}
        />
      )}
      <div className={styles.info}>
        <div className={styles.title}>{title}</div>
        {reason && <div className={styles.reason}>{reason}</div>}
      </div>
    </div>
  );
};

export default VideoCard;
