import React, { useRef, useState } from 'react';
import { ProTable, ActionType, ProColumns } from '@ant-design/pro-components';
import { adminApi } from '../../api';
import { Drawer, List, Typography, Space } from 'antd';

const { Text } = Typography;

const ConversationList: React.FC = () => {
    const actionRef = useRef<ActionType>(null);
    const [detailVisible, setDetailVisible] = useState(false);
    const [detailLoading, setDetailLoading] = useState(false);
    const [currentMessages, setCurrentMessages] = useState<any[]>([]);
    const [currentSessionId, setCurrentSessionId] = useState<number | null>(null);

    const fetchDetail = async (id: number) => {
        setCurrentSessionId(id);
        setDetailVisible(true);
        setDetailLoading(true);
        try {
            const res: any = await adminApi.getConversationDetail(id);
            if (res.success && res.data) {
                setCurrentMessages(res.data.messages || []);
            }
        } catch (error) {
            // ...
        } finally {
            setDetailLoading(false);
        }
    };

    const columns: ProColumns<any>[] = [
        {
            title: '会话ID',
            dataIndex: 'id',
            width: 80,
            search: false,
        },
        {
            title: '搜索用户ID',
            dataIndex: 'user_id',
        },
        {
            title: '用户手机号(展示)',
            dataIndex: ['user', 'phone'],
            search: false,
            render: (_, record) => record.user?.phone || '游客',
        },
        {
            title: '场景ID',
            dataIndex: 'scene_id',
            search: false,
        },
        {
            title: '消息数',
            dataIndex: 'message_count',
            search: false,
        },
        {
            title: '开始时间',
            dataIndex: 'started_at',
            valueType: 'dateTime',
            search: false,
        },
        {
            title: '结束时间',
            dataIndex: 'ended_at',
            valueType: 'dateTime',
            search: false,
        },
        {
            title: '操作',
            valueType: 'option',
            render: (_, record) => [
                <a key="view" onClick={() => fetchDetail(record.id)}>
                    查看聊天内容
                </a>,
            ],
        },
    ];

    return (
        <div style={{ padding: 24, background: '#f5f5f5', minHeight: '100%' }}>
            <ProTable<any>
                headerTitle="会话记录"
                actionRef={actionRef}
                rowKey="id"
                // 将 params 转换为后端要求的 user_id, page, page_size
                request={async (params) => {
                    const { current, pageSize, user_id } = params as any;
                    try {
                        const res: any = await adminApi.getConversations({
                            page: current,
                            page_size: pageSize,
                            user_id: user_id ? Number(user_id) : undefined,
                        });
                        if (res.success && res.data) {
                            return {
                                data: res.data.items,
                                success: true,
                                total: res.data.total,
                            };
                        }
                    } catch (e) { }
                    return { data: [], success: false, total: 0 };
                }}
                columns={columns}
                pagination={{
                    pageSize: 20
                }}
                search={{
                    labelWidth: 'auto',
                }}
            />

            <Drawer
                title={`会话详情 - #${currentSessionId}`}
                width={500}
                placement="right"
                onClose={() => setDetailVisible(false)}
                open={detailVisible}
            >
                <List
                    loading={detailLoading}
                    dataSource={currentMessages}
                    renderItem={(msg: any) => (
                        <List.Item>
                            <List.Item.Meta
                                title={
                                    <Space>
                                        <Text strong type={msg.role === 'user' ? 'success' : 'secondary'}>
                                            {msg.role === 'user' ? '🙋 用户' : '🤖 AI'}
                                        </Text>
                                        <Text type="secondary" style={{ fontSize: 12 }}>
                                            {new Date(msg.created_at).toLocaleString()}
                                        </Text>
                                        {msg.role === 'ai' && (
                                            <Text type="secondary" style={{ fontSize: 12 }}>
                                                {msg.tokens_used} tokens
                                            </Text>
                                        )}
                                    </Space>
                                }
                                description={
                                    <div style={{
                                        marginTop: 8,
                                        padding: 12,
                                        background: msg.role === 'user' ? '#f6ffed' : '#e6f7ff',
                                        borderRadius: 8,
                                        whiteSpace: 'pre-wrap',
                                        wordBreak: 'break-all'
                                    }}>
                                        {msg.content}
                                    </div>
                                }
                            />
                        </List.Item>
                    )}
                />
            </Drawer>
        </div>
    );
};

export default ConversationList;
