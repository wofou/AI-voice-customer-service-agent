import { useEffect, useState, useRef } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { NavBar, Toast, SpinLoading, ErrorBlock } from 'antd-mobile';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import Apis from '@/api';
import styles from './index.module.less';

interface SharedMessage {
  id: number;
  role: 'user' | 'ai';
  content: string;
  created_at: string;
}

interface SharedData {
  session: {
    id: number;
    scene_id: string;
    message_count: number;
    started_at: string;
  };
  messages: SharedMessage[];
}

export default function SharedView() {
  const { token } = useParams<{ token: string }>();
  const navigate = useNavigate();
  const [data, setData] = useState<SharedData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const listRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!token) return;

    const fetchSharedData = async () => {
      try {
        setLoading(true);
        const res: any = await Apis.getSharedSession(token);
        if (res?.success) {
          setData(res.data);
          // 滚动到底部
          setTimeout(() => {
            if (listRef.current) {
              listRef.current.scrollTop = listRef.current.scrollHeight;
            }
          }, 100);
        } else {
          setError(res?.error || '分享链接已失效或不存在');
        }
      } catch (err) {
        setError('获取分享内容失败，请检查网络');
      } finally {
        setLoading(false);
      }
    };

    fetchSharedData();
  }, [token]);

  // 工具函数：解析图片标签并拆分文本
  const renderMessageContent = (content: string) => {
    const parts = content.split(/(\[img:[^\]]+\])/);
    return parts.map((part, index) => {
      if (part.startsWith('[img:') && part.endsWith(']')) {
        const imageId = part.substring(5, part.length - 1);
        const imageUrl = `/ark-h5/api/image_chat/images/${imageId}`;
        return (
          <div key={index} className={styles.imageWrapper}>
            <img src={imageUrl} alt="User Uploaded" className={styles.msgImage} />
          </div>
        );
      }
      if (!part.trim()) return null;
      return (
        <div key={index} className={styles.markdownWrapper}>
          <ReactMarkdown remarkPlugins={[remarkGfm]}>{part}</ReactMarkdown>
        </div>
      );
    });
  };

  const handleGoHome = () => {
    navigate('/', { replace: true });
  };

  return (
    <div className={styles.container}>
      <NavBar onBack={handleGoHome} backArrow={<span style={{ fontSize: '14px' }}>首页</span>}>
        对话分享
      </NavBar>

      <div className={styles.contentWrapper} ref={listRef}>
        {loading ? (
          <div className={styles.loadingContainer}>
            <SpinLoading color="primary" style={{ '--size': '36px' }} />
            <span>正在加载对话内容...</span>
          </div>
        ) : error ? (
          <div className={styles.errorContainer}>
             <ErrorBlock status="empty" title={error} description="可能是原作者已删除了该会话" />
          </div>
        ) : data?.messages?.length ? (
          <div className={styles.messageList}>
            {/* 时间头 */}
            {data.session.started_at && (
              <div className={styles.timeDivider}>
                {new Date(data.session.started_at).toLocaleString([], {
                    year: 'numeric', month: '2-digit', day: '2-digit',
                    hour: '2-digit', minute: '2-digit'
                })}
              </div>
            )}
            
            {data.messages.map((msg) => {
              const isUser = msg.role === 'user';
              return (
                <div key={msg.id} className={`${styles.messageItem} ${isUser ? styles.userMessage : styles.aiMessage}`}>
                  {!isUser && (
                    <div className={styles.avatar}>AI</div>
                  )}
                  <div className={styles.bubble}>
                    {renderMessageContent(msg.content)}
                  </div>
                  {isUser && (
                     <div className={styles.avatar}>我</div>
                  )}
                </div>
              );
            })}
            
            {/* 结束语引流区 */}
            <div className={styles.footerPromo}>
              <div className={styles.promoLine}></div>
              <p>以上为AI助手对话记录，赶快来体验吧！</p>
              <button className={styles.promoBtn} onClick={handleGoHome}>
                🚀 立即使用 AI助手
              </button>
            </div>
          </div>
        ) : (
          <div className={styles.emptyContainer}>该对话暂无消息</div>
        )}
      </div>
    </div>
  );
}
