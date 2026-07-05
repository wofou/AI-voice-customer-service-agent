import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { NavBar, InfiniteScroll, Toast, ErrorBlock, SwipeAction, Dialog } from 'antd-mobile';
import { useTranslation } from 'react-i18next';
import Apis from '@/api';
import styles from './index.module.less';

// 消息会话的类型定义
interface ChatSession {
    id: number;
    room_id: string;
    scene_id: string;
    started_at: string;
    ended_at: string | null;
    message_count: number;
}

export default function Messages() {
    const navigate = useNavigate();
    const [sessions, setSessions] = useState<ChatSession[]>([]);
    const [hasMore, setHasMore] = useState(true);
    const [page, setPage] = useState(1);
    const [error, setError] = useState(false);
    const { t } = useTranslation();

    // 格式化时间显示
    const formatTime = (isoString: string) => {
        const date = new Date(isoString);
        return date.toLocaleString('zh-CN', {
            month: '2-digit',
            day: '2-digit',
            hour: '2-digit',
            minute: '2-digit'
        });
    };

    // 截取特定前缀显示友好的场景名称
    const getSceneName = (sceneId: string) => {
        if (!sceneId) return '未知场景';
        // 简单按常见场景或前缀展示
        if (sceneId.includes('ai_tutor')) return 'AI 家教';
        if (sceneId.includes('crm')) return '业务咨询';
        if (sceneId.includes('interview')) return '模拟面试';
        return sceneId;
    };

    const loadMore = async () => {
        try {
            const res = await Apis.getChatSessions(page, 15);
            if (res.success && res.data) {
                const newSessions = res.data.items || [];
                setSessions(val => [...val, ...newSessions]);
                setHasMore(page < res.data.pages);
                setPage(page + 1);
                setError(false);
            } else {
                setHasMore(false);
            }
        } catch (err) {
            console.error('Failed to load sessions:', err);
            setError(true);
            Toast.show({ content: t('common.error'), icon: 'fail' });
            throw err; // 让 InfiniteScroll 知道出错了
        }
    };

    const handleDelete = async (sessionId: number) => {
        try {
            const res = await Apis.deleteChatSession(sessionId);
            if (res.success) {
                setSessions(prev => prev.filter(s => s.id !== sessionId));
                Toast.show({ content: t('common.confirm'), icon: 'success' });
            } else {
                Toast.show({ content: res.error || t('common.error'), icon: 'fail' });
            }
        } catch (err) {
            console.error('Failed to delete session:', err);
            Toast.show({ content: '网路请求失败', icon: 'fail' });
        }
    };

    return (
        <div className={styles.container}>
            <div className={styles.navHeader}>
                <NavBar onBack={() => navigate(-1)}>{t('messages.title')}</NavBar>
            </div>

            <div className={styles.listContainer}>
                {error && sessions.length === 0 ? (
                    <ErrorBlock status="default" title={t('common.error')} />
                ) : sessions.length === 0 && !hasMore ? (
                    <ErrorBlock status="empty" title={t('messages.empty')} />
                ) : (
                    <>
                        {sessions.map(session => (
                            <div key={session.id} className={styles.swipeWrapper}>
                                <SwipeAction
                                    rightActions={[
                                        {
                                            key: 'delete',
                                            text: t('common.confirm', '删除'),
                                            color: 'danger',
                                            onClick: () => {
                                                Dialog.confirm({
                                                    content: '确认永久删除此对话的所有记录吗？',
                                                    onConfirm: () => handleDelete(session.id),
                                                });
                                            },
                                        },
                                    ]}
                                >
                                    <div 
                                        className={styles.sessionCard}
                                        onClick={() => navigate(`/profile/messages/${session.id}`)}
                                    >
                                        <div className={styles.cardHeader}>
                                            <span className={styles.sceneTag}>
                                                {getSceneName(session.scene_id)}
                                            </span>
                                            <span className={styles.timeStr}>
                                                {formatTime(session.started_at)}
                                            </span>
                                        </div>
                                        <div className={styles.cardBody}>
                                            <div className={styles.infoRow}>
                                                <span className={styles.label}>消息数:</span>
                                                <span className={styles.value}>{session.message_count} 条</span>
                                            </div>
                                            <div className={styles.infoRow}>
                                                <span className={styles.label}>状态:</span>
                                                <span className={`${styles.status} ${session.ended_at ? styles.statusEnded : styles.statusActive}`}>
                                                    {session.ended_at ? '已结束' : '进行中'}
                                                </span>
                                            </div>
                                        </div>
                                        <div className={styles.arrow}>›</div>
                                    </div>
                                </SwipeAction>
                            </div>
                        ))}
                    </>
                )}
                
                <InfiniteScroll loadMore={loadMore} hasMore={hasMore} />
            </div>
        </div>
    );
}
