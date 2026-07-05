/**
 * AI 状态组件 - 头像 + 呼吸/说话动画
 */

import React from 'react';
import styles from './index.module.less';

interface AiStatusProps {
  icon?: string;
  name: string;
  isTalking: boolean;
  isThinking: boolean;
  isConnecting: boolean;
  isError?: boolean;
  text?: string;
}

export default function AiStatus({ icon, name, isTalking, isThinking, isConnecting, isError, text }: AiStatusProps) {
  const animClass = isError
    ? styles.error
    : isTalking
      ? styles.talking
      : isThinking
        ? styles.thinking
        : isConnecting
          ? styles.connecting
          : styles.idle;

  // 根据当前状态渲染不同的指示器内容（文字或动画）
  const renderIndicator = () => {
    if (isError) {
      return <span className={styles.errorText}>{text || '服务异常'}</span>;
    }
    if (isConnecting) {
      return <span>{text || '连接中...'}</span>;
    }
    if (isTalking) {
      // 正在说话时显示波形条动画
      return (
        <div className={styles.waveform}>
          <span className={styles.bar}></span>
          <span className={styles.bar}></span>
          <span className={styles.bar}></span>
          <span className={styles.bar}></span>
        </div>
      );
    }
    if (isThinking) {
      // 思考中显示跳动的小圆点
      return (
        <div className={styles.dots}>
          <span className={styles.dot}></span>
          <span className={styles.dot}></span>
          <span className={styles.dot}></span>
        </div>
      );
    }
    // 空闲或其他状态
    return <span>{text || '聆听中'}</span>;
  };

  return (
    <div className={`${styles.wrapper} ${animClass}`}>
      <div className={styles.avatarWrap}>
        <div className={styles.ripple} />
        <div className={styles.ripple2} />
        <div className={styles.avatar}>
          {icon ? (
            <img src={icon} alt={name} />
          ) : (
            <span className={styles.emoji}>🤖</span>
          )}
        </div>
      </div>
      
      {/* 状态指示器区（文本或动态图形） */}
      <div className={styles.indicatorArea}>
        {renderIndicator()}
      </div>
    </div>
  );
}
