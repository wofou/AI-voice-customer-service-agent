import React, { useRef, useState, useEffect, useCallback } from 'react';
import { PageContainer, ProTable, ActionType, ProColumns } from '@ant-design/pro-components';
import {
    Tag, Badge, message, Typography, Space, Button, Card, Row, Col,
    Statistic, Modal, Drawer, Input, Descriptions, Empty, Spin,
} from 'antd';
import {
    PhoneOutlined, CheckCircleOutlined, UserSwitchOutlined,
    ClockCircleOutlined, AlertOutlined, MessageOutlined,
    SendOutlined,
} from '@ant-design/icons';
import {
    getHandoffRequests, getHandoffDetail, claimHandoff, resolveHandoff,
    getHandoffStats, getHandoffMessages, sendHandoffMessage,
    HandoffRequest, HandoffDetail, HandoffStats, HandoffMessage,
} from '@/api/handoff';
import dayjs from 'dayjs';
import relativeTime from 'dayjs/plugin/relativeTime';
import 'dayjs/locale/zh-cn';

dayjs.extend(relativeTime);
dayjs.locale('zh-cn');

const { Text, Paragraph } = Typography;
const { TextArea } = Input;

const HandoffList: React.FC = () => {
    const actionRef = useRef<ActionType>(null);
    const [stats, setStats] = useState<HandoffStats | null>(null);
    const [drawerVisible, setDrawerVisible] = useState(false);
    const [detail, setDetail] = useState<HandoffDetail | null>(null);
    const [detailLoading, setDetailLoading] = useState(false);
    const [resolveNote, setResolveNote] = useState('');

    // 实时聊天状态
    const [chatMessages, setChatMessages] = useState<HandoffMessage[]>([]);
    const [inputValue, setInputValue] = useState('');
    const [sending, setSending] = useState(false);
    const chatEndRef = useRef<HTMLDivElement>(null);
    const pollTimerRef = useRef<ReturnType<typeof setInterval> | null>(null);

    // 加载统计数据
    const loadStats = useCallback(async () => {
        try {
            const res = await getHandoffStats();
            if (res.success) setStats(res.data);
        } catch { /* ignore */ }
    }, []);

    useEffect(() => {
        loadStats();
        // 30 秒自动刷新统计
        const timer = setInterval(() => {
            loadStats();
            actionRef.current?.reload(true);
        }, 30000);
        return () => clearInterval(timer);
    }, [loadStats]);

    // 滚动到底部
    const scrollToBottom = useCallback(() => {
        setTimeout(() => {
            chatEndRef.current?.scrollIntoView({ behavior: 'smooth' });
        }, 100);
    }, []);

    // 开始轮询消息
    const startPolling = useCallback((handoffId: number) => {
        // 先停止旧的轮询
        if (pollTimerRef.current) {
            clearInterval(pollTimerRef.current);
        }

        // 初始加载全部消息
        getHandoffMessages(handoffId, 0).then(res => {
            if (res.success) {
                setChatMessages(res.data);
                scrollToBottom();
            }
        });

        // 每 3 秒增量拉取新消息
        pollTimerRef.current = setInterval(async () => {
            try {
                // 获取当前最大 message id 作为增量起点
                const maxId = chatMessages.length > 0
                    ? Math.max(...chatMessages.map(m => m.id))
                    : 0;
                const res = await getHandoffMessages(handoffId, maxId);
                if (res.success && res.data.length > 0) {
                    setChatMessages(prev => {
                        // 去重合并
                        const existingIds = new Set(prev.map(m => m.id));
                        const newMsgs = res.data.filter(m => !existingIds.has(m.id));
                        if (newMsgs.length > 0) {
                            scrollToBottom();
                            return [...prev, ...newMsgs];
                        }
                        return prev;
                    });
                }
            } catch { /* ignore */ }
        }, 3000);
    }, [scrollToBottom]);

    // 停止轮询
    const stopPolling = useCallback(() => {
        if (pollTimerRef.current) {
            clearInterval(pollTimerRef.current);
            pollTimerRef.current = null;
        }
    }, []);

    // 查看详情 + 打开聊天面板
    const handleViewDetail = async (id: number) => {
        setDrawerVisible(true);
        setDetailLoading(true);
        setResolveNote('');
        setChatMessages([]);
        setInputValue('');
        try {
            const res = await getHandoffDetail(id);
            if (res.success) {
                setDetail(res.data);
                // 如果状态是 claimed，自动开始聊天轮询
                if (res.data.status === 'claimed' || res.data.status === 'pending') {
                    startPolling(id);
                }
            } else {
                message.error(res.error || '加载失败');
            }
        } catch {
            message.error('加载详情失败');
        } finally {
            setDetailLoading(false);
        }
    };

    // 关闭抽屉时停止轮询
    const handleCloseDrawer = () => {
        setDrawerVisible(false);
        stopPolling();
    };

    // 认领
    const handleClaim = async (id: number) => {
        try {
            const res = await claimHandoff(id);
            if (res.success) {
                message.success('认领成功，可以开始与用户对话');
                actionRef.current?.reload(true);
                loadStats();
                // 认领后重新加载详情并开始轮询
                if (detail?.id === id) {
                    handleViewDetail(id);
                }
            } else {
                message.error(res.error || '认领失败');
            }
        } catch {
            message.error('操作失败');
        }
    };

    // 标记解决
    const handleResolve = async (id: number) => {
        Modal.confirm({
            title: '标记已解决',
            content: (
                <TextArea
                    placeholder="处理备注（可选）"
                    rows={3}
                    onChange={(e) => setResolveNote(e.target.value)}
                />
            ),
            onOk: async () => {
                try {
                    const res = await resolveHandoff(id, resolveNote);
                    if (res.success) {
                        message.success('已标记解决');
                        actionRef.current?.reload(true);
                        loadStats();
                        stopPolling();
                        if (detail?.id === id) handleViewDetail(id);
                    } else {
                        message.error(res.error || '操作失败');
                    }
                } catch {
                    message.error('操作失败');
                }
            },
        });
    };

    // 发送消息
    const handleSendMessage = async () => {
        if (!inputValue.trim() || !detail) return;
        setSending(true);
        try {
            const res = await sendHandoffMessage(detail.id, inputValue.trim());
            if (res.success && res.data) {
                // 立即追加到本地消息列表
                setChatMessages(prev => {
                    const existingIds = new Set(prev.map(m => m.id));
                    if (!existingIds.has(res.data!.id)) {
                        return [...prev, res.data!];
                    }
                    return prev;
                });
                setInputValue('');
                scrollToBottom();
            } else {
                message.error(res.error || '发送失败');
            }
        } catch {
            message.error('发送失败');
        } finally {
            setSending(false);
        }
    };

    // 回车发送
    const handleKeyDown = (e: React.KeyboardEvent) => {
        if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault();
            handleSendMessage();
        }
    };

    // 优先级渲染
    const renderPriority = (p: string) => {
        if (p === 'urgent') return <Tag icon={<AlertOutlined />} color="red">紧急</Tag>;
        return <Tag color="blue">普通</Tag>;
    };

    // 状态渲染
    const renderStatus = (s: string) => {
        const map: Record<string, { status: 'default' | 'processing' | 'success' | 'error'; text: string }> = {
            pending: { status: 'processing', text: '待处理' },
            claimed: { status: 'default', text: '处理中' },
            resolved: { status: 'success', text: '已解决' },
            expired: { status: 'error', text: '已过期' },
        };
        const item = map[s] || { status: 'default' as const, text: s };
        return <Badge status={item.status} text={item.text} />;
    };

    // 等待时长
    const renderWaitTime = (created_at: string, status: string) => {
        if (status === 'resolved') return <Text type="secondary">已结束</Text>;
        const minutes = dayjs().diff(dayjs(created_at), 'minute');
        const color = minutes > 30 ? '#ff4d4f' : minutes > 10 ? '#faad14' : '#52c41a';
        return (
            <Text style={{ color, fontWeight: minutes > 30 ? 'bold' : 'normal' }}>
                {minutes < 60 ? `${minutes} 分钟` : `${Math.floor(minutes / 60)}h${minutes % 60}m`}
            </Text>
        );
    };

    const columns: ProColumns<HandoffRequest>[] = [
        {
            title: 'ID',
            dataIndex: 'id',
            width: 60,
            search: false,
        },
        {
            title: '转接原因',
            dataIndex: 'reason',
            width: 250,
            ellipsis: true,
            search: false,
        },
        {
            title: '优先级',
            dataIndex: 'priority',
            width: 100,
            valueType: 'select',
            valueEnum: {
                urgent: { text: '紧急' },
                normal: { text: '普通' },
            },
            render: (_, r) => renderPriority(r.priority),
        },
        {
            title: '状态',
            dataIndex: 'status',
            width: 100,
            valueType: 'select',
            valueEnum: {
                pending: { text: '待处理' },
                claimed: { text: '处理中' },
                resolved: { text: '已解决' },
                expired: { text: '已过期' },
            },
            render: (_, r) => renderStatus(r.status),
        },
        {
            title: '用户',
            dataIndex: 'user_id',
            width: 100,
            search: false,
            render: (_, r) => r.user_id ? <Text>用户#{r.user_id}</Text> : <Text type="secondary">游客</Text>,
        },
        {
            title: '等待时长',
            dataIndex: 'created_at',
            width: 120,
            search: false,
            render: (_, r) => renderWaitTime(r.created_at, r.status),
        },
        {
            title: '创建时间',
            dataIndex: 'created_at',
            valueType: 'dateTime',
            width: 160,
            search: false,
        },
        {
            title: '操作',
            valueType: 'option',
            width: 240,
            render: (_, record) => {
                const actions = [];
                actions.push(
                    <Button key="view" type="link" size="small" icon={<MessageOutlined />}
                        onClick={() => handleViewDetail(record.id)}>
                        {record.status === 'claimed' ? '聊天' : '查看'}
                    </Button>
                );
                if (record.status === 'pending') {
                    actions.push(
                        <Button key="claim" type="link" size="small" icon={<UserSwitchOutlined />}
                            onClick={() => handleClaim(record.id)}>
                            认领
                        </Button>
                    );
                }
                if (record.status === 'claimed') {
                    actions.push(
                        <Button key="resolve" type="link" size="small" style={{ color: '#52c41a' }}
                            icon={<CheckCircleOutlined />}
                            onClick={() => handleResolve(record.id)}>
                            标记解决
                        </Button>
                    );
                }
                return <Space>{actions}</Space>;
            },
        },
    ];

    // 判断是否显示聊天面板
    const showChatPanel = detail && (detail.status === 'claimed' || detail.status === 'pending');

    return (
        <PageContainer title="人工转接工作台">
            {/* 统计卡片 */}
            {stats && (
                <Row gutter={16} style={{ marginBottom: 16 }}>
                    <Col span={6}>
                        <Card size="small">
                            <Statistic
                                title="待处理"
                                value={stats.today_pending}
                                prefix={<ClockCircleOutlined style={{ color: '#1890ff' }} />}
                                valueStyle={{ color: stats.today_pending > 0 ? '#1890ff' : undefined }}
                            />
                        </Card>
                    </Col>
                    <Col span={6}>
                        <Card size="small">
                            <Statistic
                                title="处理中"
                                value={stats.today_claimed}
                                prefix={<UserSwitchOutlined style={{ color: '#faad14' }} />}
                                valueStyle={{ color: '#faad14' }}
                            />
                        </Card>
                    </Col>
                    <Col span={6}>
                        <Card size="small">
                            <Statistic
                                title="今日已解决"
                                value={stats.today_resolved}
                                prefix={<CheckCircleOutlined style={{ color: '#52c41a' }} />}
                                valueStyle={{ color: '#52c41a' }}
                            />
                        </Card>
                    </Col>
                    <Col span={6}>
                        <Card size="small">
                            <Statistic
                                title="平均响应时间"
                                value={stats.avg_response_minutes}
                                suffix="分钟"
                                prefix={<ClockCircleOutlined />}
                            />
                        </Card>
                    </Col>
                </Row>
            )}

            {/* 请求列表 */}
            <ProTable<HandoffRequest>
                columns={columns}
                actionRef={actionRef}
                rowKey="id"
                rowClassName={(record) => record.priority === 'urgent' && record.status === 'pending' ? 'ant-table-row-urgent' : ''}
                request={async (params) => {
                    const res = await getHandoffRequests({
                        page: params.current || 1,
                        page_size: params.pageSize || 20,
                        status: params.status,
                        priority: params.priority,
                    });
                    return {
                        data: res.data.items,
                        success: true,
                        total: res.data.total,
                    };
                }}
                pagination={{ defaultPageSize: 20 }}
                headerTitle={
                    <Space>
                        <PhoneOutlined /> 转接请求列表
                        <Text type="secondary" style={{ fontSize: 12, fontWeight: 'normal' }}>
                            每 30 秒自动刷新
                        </Text>
                    </Space>
                }
            />

            {/* 详情 + 聊天抽屉 */}
            <Drawer
                title={detail ? `转接请求 #${detail.id}${detail.status === 'claimed' ? ' — 实时聊天' : ''}` : '请求详情'}
                width={700}
                open={drawerVisible}
                onClose={handleCloseDrawer}
                loading={detailLoading}
                styles={{ body: { display: 'flex', flexDirection: 'column', padding: 0 } }}
            >
                {detail && (
                    <div style={{ display: 'flex', flexDirection: 'column', height: '100%' }}>
                        {/* 头部信息 */}
                        <div style={{ padding: '16px 24px', borderBottom: '1px solid #f0f0f0', flexShrink: 0 }}>
                            <Descriptions column={2} bordered size="small">
                                <Descriptions.Item label="状态">{renderStatus(detail.status)}</Descriptions.Item>
                                <Descriptions.Item label="优先级">{renderPriority(detail.priority)}</Descriptions.Item>
                                <Descriptions.Item label="转接原因" span={2}>{detail.reason}</Descriptions.Item>
                                <Descriptions.Item label="创建时间">
                                    {detail.created_at ? dayjs(detail.created_at).format('YYYY-MM-DD HH:mm:ss') : '-'}
                                </Descriptions.Item>
                                <Descriptions.Item label="认领时间">
                                    {detail.claimed_at ? dayjs(detail.claimed_at).format('YYYY-MM-DD HH:mm:ss') : '-'}
                                </Descriptions.Item>
                                {detail.user_info && (
                                    <>
                                        <Descriptions.Item label="用户昵称">
                                            {detail.user_info.nickname || '未设置'}
                                        </Descriptions.Item>
                                        <Descriptions.Item label="手机号">
                                            {detail.user_info.phone || '-'}
                                        </Descriptions.Item>
                                    </>
                                )}
                                {detail.note && (
                                    <Descriptions.Item label="处理备注" span={2}>{detail.note}</Descriptions.Item>
                                )}
                            </Descriptions>

                            {/* 操作按钮 */}
                            <Space style={{ marginTop: 12 }}>
                                {detail.status === 'pending' && (
                                    <Button type="primary" icon={<UserSwitchOutlined />}
                                        onClick={() => handleClaim(detail.id)}>
                                        认领并开始对话
                                    </Button>
                                )}
                                {detail.status === 'claimed' && (
                                    <Button type="primary" style={{ background: '#52c41a', borderColor: '#52c41a' }}
                                        icon={<CheckCircleOutlined />}
                                        onClick={() => handleResolve(detail.id)}>
                                        标记解决
                                    </Button>
                                )}
                            </Space>
                        </div>

                        {/* 聊天区域 */}
                        <div style={{ flex: 1, display: 'flex', flexDirection: 'column', minHeight: 0 }}>
                            {/* 对话记录 + 实时消息 */}
                            <div style={{
                                flex: 1,
                                overflowY: 'auto',
                                padding: '16px 24px',
                                background: '#fafafa',
                            }}>
                                {/* AI 对话上下文 */}
                                {detail.conversation && detail.conversation.length > 0 && (
                                    <div style={{ marginBottom: 16 }}>
                                        <Text type="secondary" style={{ fontSize: 12, display: 'block', textAlign: 'center', marginBottom: 12 }}>
                                            —— AI 对话记录 ——
                                        </Text>
                                        {detail.conversation.map((msg, idx) => (
                                            <div key={`ai-${idx}`} style={{
                                                display: 'flex',
                                                justifyContent: msg.role === 'user' ? 'flex-end' : 'flex-start',
                                                marginBottom: 8,
                                            }}>
                                                <div style={{
                                                    maxWidth: '75%',
                                                    padding: '8px 12px',
                                                    borderRadius: 12,
                                                    background: msg.role === 'user' ? '#1890ff' : '#fff',
                                                    color: msg.role === 'user' ? '#fff' : '#333',
                                                    border: msg.role === 'user' ? 'none' : '1px solid #e8e8e8',
                                                    boxShadow: '0 1px 2px rgba(0,0,0,0.06)',
                                                }}>
                                                    <div style={{ fontSize: 11, opacity: 0.7, marginBottom: 2 }}>
                                                        {msg.role === 'user' ? '👤 用户' : '🤖 AI'}
                                                        {msg.created_at && (
                                                            <span style={{ marginLeft: 6 }}>
                                                                {dayjs(msg.created_at).format('HH:mm:ss')}
                                                            </span>
                                                        )}
                                                    </div>
                                                    <div style={{ whiteSpace: 'pre-wrap', wordBreak: 'break-word' }}>
                                                        {msg.content}
                                                    </div>
                                                </div>
                                            </div>
                                        ))}
                                    </div>
                                )}

                                {/* 转人工分隔线 */}
                                {showChatPanel && (detail.conversation?.length ?? 0) > 0 && (
                                    <div style={{ textAlign: 'center', margin: '12px 0' }}>
                                        <Text type="secondary" style={{ fontSize: 12, background: '#fafafa', padding: '0 12px' }}>
                                            —— 以下为人工客服对话 ——
                                        </Text>
                                    </div>
                                )}

                                {/* 实时聊天消息 */}
                                {showChatPanel && chatMessages.map(msg => (
                                    <div key={`chat-${msg.id}`} style={{
                                        display: 'flex',
                                        justifyContent: msg.sender_role === 'user' ? 'flex-end' : 'flex-start',
                                        marginBottom: 8,
                                    }}>
                                        <div style={{
                                            maxWidth: '75%',
                                            padding: '8px 12px',
                                            borderRadius: 12,
                                            background: msg.sender_role === 'user' ? '#1890ff' : '#52c41a',
                                            color: '#fff',
                                            boxShadow: '0 1px 2px rgba(0,0,0,0.06)',
                                        }}>
                                            <div style={{ fontSize: 11, opacity: 0.8, marginBottom: 2 }}>
                                                {msg.sender_role === 'user' ? '👤 用户' : '👩‍💼 客服'}
                                                <span style={{ marginLeft: 6 }}>
                                                    {dayjs(msg.created_at).format('HH:mm:ss')}
                                                </span>
                                            </div>
                                            <div style={{ whiteSpace: 'pre-wrap', wordBreak: 'break-word' }}>
                                                {msg.content}
                                            </div>
                                        </div>
                                    </div>
                                ))}

                                {/* 无消息提示 */}
                                {showChatPanel && chatMessages.length === 0 && (
                                    <div style={{ textAlign: 'center', padding: '24px 0' }}>
                                        <Empty
                                            description={detail.status === 'pending' ? '认领后即可开始对话' : '等待用户发送消息...'}
                                            image={Empty.PRESENTED_IMAGE_SIMPLE}
                                        />
                                    </div>
                                )}

                                {/* 已解决提示 */}
                                {detail.status === 'resolved' && (
                                    <div style={{ textAlign: 'center', padding: '24px 0' }}>
                                        <Text type="success">✅ 此转接已标记解决</Text>
                                        {detail.resolved_at && (
                                            <div>
                                                <Text type="secondary" style={{ fontSize: 12 }}>
                                                    解决时间: {dayjs(detail.resolved_at).format('YYYY-MM-DD HH:mm:ss')}
                                                </Text>
                                            </div>
                                        )}
                                    </div>
                                )}

                                {/* 自动滚底锚点 */}
                                <div ref={chatEndRef} />
                            </div>

                            {/* 输入框（仅 claimed 状态显示） */}
                            {detail.status === 'claimed' && (
                                <div style={{
                                    padding: '12px 24px',
                                    borderTop: '1px solid #f0f0f0',
                                    background: '#fff',
                                    flexShrink: 0,
                                }}>
                                    <div style={{ display: 'flex', gap: 8 }}>
                                        <TextArea
                                            value={inputValue}
                                            onChange={e => setInputValue(e.target.value)}
                                            onKeyDown={handleKeyDown}
                                            placeholder="输入回复内容，Enter 发送，Shift+Enter 换行"
                                            autoSize={{ minRows: 1, maxRows: 4 }}
                                            disabled={sending}
                                            style={{ flex: 1 }}
                                        />
                                        <Button
                                            type="primary"
                                            icon={<SendOutlined />}
                                            onClick={handleSendMessage}
                                            loading={sending}
                                            disabled={!inputValue.trim()}
                                        >
                                            发送
                                        </Button>
                                    </div>
                                    <div style={{ marginTop: 4 }}>
                                        <Text type="secondary" style={{ fontSize: 11 }}>
                                            💡 用户下次发送消息时会收到您的回复（通过 RTC 回调推送）
                                        </Text>
                                    </div>
                                </div>
                            )}
                        </div>
                    </div>
                )}
            </Drawer>

            {/* urgent 行高亮样式 */}
            <style>{`
                .ant-table-row-urgent td {
                    background: #fff1f0 !important;
                }
                .ant-table-row-urgent:hover td {
                    background: #ffccc7 !important;
                }
            `}</style>
        </PageContainer>
    );
};

export default HandoffList;
