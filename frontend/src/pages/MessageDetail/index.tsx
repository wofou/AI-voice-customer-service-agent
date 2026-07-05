import { useState, useEffect, useRef } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { NavBar, Toast, ErrorBlock, PullToRefresh, Dialog } from 'antd-mobile';
import ReactMarkdown from 'react-markdown';
import Apis from '@/api';
import styles from './index.module.less';

interface ChatMessage {
    id: number;
    role: string;
    content: string;
    created_at: string;
}

const ShareIcon = () => (
  <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <path d="M4 12v8a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-8" />
    <polyline points="16 6 12 2 8 6" />
    <line x1="12" y1="2" x2="12" y2="15" />
  </svg>
);

export default function MessageDetail() {
    const { sessionId } = useParams<{ sessionId: string }>();
    const navigate = useNavigate();
    const [messages, setMessages] = useState<ChatMessage[]>([]);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState(false);
    const [page, setPage] = useState(1);
    const [hasMore, setHasMore] = useState(true);
    const [sharing, setSharing] = useState(false);
    const scrollRef = useRef<HTMLDivElement>(null);

    useEffect(() => {
        if (!sessionId) return;
        
        const fetchMessages = async () => {
            try {
                setLoading(true);
                const res = await Apis.getSessionMessages(Number(sessionId), 1, 20);
                if (res.success && res.data) {
                    setMessages(res.data.messages || []);
                    setHasMore(res.data.has_more !== false && (res.data.messages?.length || 0) === 20);
                    setPage(2);
                    setError(false);
                } else {
                    setError(true);
                }
            } catch (err) {
                console.error('Failed to load session messages:', err);
                setError(true);
                Toast.show({ content: '加载失败或无权限访问', icon: 'fail' });
            } finally {
                setLoading(false);
            }
        };

        fetchMessages();
    }, [sessionId]);

    // 加载完成后滚动到底部
    useEffect(() => {
        if (!loading && messages.length > 0 && scrollRef.current) {
            scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
        }
    }, [loading, messages]);

    const formatTime = (isoString: string) => {
        const date = new Date(isoString);
        return date.toLocaleTimeString('zh-CN', {
            hour: '2-digit',
            minute: '2-digit'
        });
    };

    const loadMore = async () => {
        if (!hasMore || !sessionId) return;
        
        try {
            const res = await Apis.getSessionMessages(Number(sessionId), page, 20);
            if (res.success && res.data) {
                const newMessages = res.data.messages || [];
                // 记住滚动容器当前的总高度和滚动位置
                const scrollElement = scrollRef.current;
                const previousHeight = scrollElement ? scrollElement.scrollHeight : 0;

                setMessages(prev => [...newMessages, ...prev]);
                setHasMore(res.data.has_more !== false && newMessages.length === 20);
                setPage(prev => prev + 1);

                // 在下一帧恢复滚动位置，防止列表向上猛跳
                setTimeout(() => {
                    if (scrollElement) {
                        const newHeight = scrollElement.scrollHeight;
                        scrollElement.scrollTop = newHeight - previousHeight;
                    }
                }, 0);
            }
        } catch (err) {
            Toast.show({ content: '加载失败', icon: 'fail' });
        }
    };

    const handleShare = async () => {
        if (!sessionId || sharing) return;
        try {
            setSharing(true);
            const res: any = await Apis.shareSession(sessionId);
            if (res?.success && res.data?.share_url) {
                const fullUrl = `${window.location.origin}${res.data.share_url}`;
                Dialog.confirm({
                    title: '对话已分享',
                    content: (
                       <div style={{ wordBreak: 'break-all', fontSize: '13px', marginTop: 10 }}>
                           {fullUrl}
                       </div>
                    ),
                    confirmText: '复制链接',
                    cancelText: '关闭',
                    onConfirm: async () => {
                        try {
                            await navigator.clipboard.writeText(fullUrl);
                            Toast.show({ content: '链接已复制到剪贴板', icon: 'success' });
                        } catch (e) {
                            Toast.show({ content: '复制失败，请手动长按复制', icon: 'fail' });
                        }
                    }
                });
            } else {
                Toast.show({ content: res?.error || '分享失败', icon: 'fail' });
            }
        } catch (err) {
            Toast.show({ content: '网络错误，请稍后重试', icon: 'fail' });
        } finally {
            setSharing(false);
        }
    };

    if (loading) {
        return (
            <div className={styles.container}>
                <div className={styles.navHeader}>
                    <NavBar onBack={() => navigate(-1)}>对话详情</NavBar>
                </div>
                <div className={styles.loadingWrapper}>
                    <div className={styles.spinner}></div>
                    <p>加载历史消息中...</p>
                </div>
            </div>
        );
    }

    if (error) {
        return (
            <div className={styles.container}>
                <div className={styles.navHeader} style={{ position: 'relative' }}>
                    <NavBar onBack={() => navigate(-1)}>对话详情</NavBar>
                </div>
                <ErrorBlock status="default" title="加载失败，请重试或返回" />
            </div>
        );
    }

    return (
        <div className={styles.container}>
            <div className={styles.navHeader} style={{ position: 'relative' }}>
                <NavBar 
                    onBack={() => navigate(-1)}
                    right={
                       <div style={{ position: 'absolute', right: '16px', top: '50%', transform: 'translateY(-50%)', fontSize: 20, cursor: 'pointer', display: 'flex', alignItems: 'center', color: '#fff' }} onClick={handleShare}>
                          <ShareIcon />
                       </div>
                    }
                >
                    对话详情
                </NavBar>
            </div>

            <div className={styles.messageList} ref={scrollRef}>
                <PullToRefresh 
                    onRefresh={loadMore} 
                    disabled={!hasMore}
                    renderText={(status) => {
                        if (status === 'pulling') return '下拉加载更多';
                        if (status === 'canRelease') return '释放立即加载';
                        if (status === 'refreshing') return '加载中...';
                        return '';
                    }}
                >
                    {!hasMore && messages.length > 0 && (
                        <div className={styles.emptyTip} style={{ padding: '10px 0', fontSize: '12px', color: '#999' }}>
                            已展示全部历史消息
                        </div>
                    )}
                    {messages.length === 0 ? (
                        <div className={styles.emptyTip}>暂无对话内容</div>
                    ) : (
                        messages.map((msg, index) => {
                            const isUser = msg.role === 'user';
                            const prevMsg = index > 0 ? messages[index - 1] : null;
                            const isSameRole = prevMsg && prevMsg.role === msg.role;
                            
                            // 简单判断是否需要显示时间（如果与上一条消息相差几分钟等，此为简化版）
                            const showTime = index === 0 || 
                                (new Date(msg.created_at).getTime() - new Date(messages[index-1].created_at).getTime() > 5 * 60 * 1000);

                            // 时间分割线打断角色连续性
                            const showAvatar = !isSameRole || showTime;

                            return (
                                <div 
                                    key={msg.id} 
                                    className={`${styles.messageWrapper} ${isSameRole && !showTime ? styles.compact : ''}`}
                                >
                                    {showTime && (
                                        <div className={styles.timeDivider}>
                                            {formatTime(msg.created_at)}
                                        </div>
                                    )}
                                    <div className={`${styles.messageRow} ${isUser ? styles.rowUser : styles.rowAi}`}>
                                        <div className={`${styles.avatar} ${!showAvatar ? styles.avatarHidden : ''}`}>
                                            {isUser ? '👤' : '🤖'}
                                        </div>
                                        <div className={styles.bubble}>
                                            <div className={styles.content}>
                                                <ReactMarkdown>{msg.content}</ReactMarkdown>
                                            </div>
                                        </div>
                                    </div>
                                </div>
                            );
                        })
                    )}
                </PullToRefresh>
            </div>
        </div>
    );
}
