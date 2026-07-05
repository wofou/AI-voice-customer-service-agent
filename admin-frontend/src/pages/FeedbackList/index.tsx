import React, { useRef } from 'react';
import { Button, message, Popconfirm, Tag, Tooltip } from 'antd';
import { ProTable, ActionType, ProColumns } from '@ant-design/pro-components';
import { ThumbsUp, ThumbsDown } from 'lucide-react';
import { adminApi } from '../../api';

interface FeedbackItem {
    _index: number;
    timestamp: string;
    feedback: 'like' | 'dislike';
    message_text: string;
    user_query: string;
    room_id: string;
}

const FeedbackList: React.FC = () => {
    const actionRef = useRef<ActionType>(null);

    const handleDelete = async (index: number) => {
        try {
            const res: any = await adminApi.deleteFeedback(index);
            if (res.success) {
                message.success('删除成功');
                actionRef.current?.reload();
            } else {
                message.error(res.error || '删除失败');
            }
        } catch (error) {
            console.error(error);
            message.error('删除操作异常');
        }
    };

    const columns: ProColumns<FeedbackItem>[] = [
        {
            title: '反馈类型',
            dataIndex: 'feedback',
            width: 120,
            valueEnum: {
                like: { text: '点赞', status: 'Success' },
                dislike: { text: '点踩', status: 'Error' },
            },
            render: (dom, entity) => {
                const isLike = entity.feedback === 'like';
                return (
                    <Tag color={isLike ? 'success' : 'error'} style={{ display: 'flex', alignItems: 'center', width: 'fit-content', gap: 4 }}>
                        {isLike ? <ThumbsUp size={14} /> : <ThumbsDown size={14} />}
                        {isLike ? '赞' : '踩'}
                    </Tag>
                );
            },
        },
        {
            title: '用户提问',
            dataIndex: 'user_query',
            ellipsis: true,
            width: 300,
            render: (dom, entity) => (
                <Tooltip title={entity.user_query} placement="topLeft" color="#2db7f5">
                    <span style={{ cursor: 'pointer' }}>{entity.user_query || '-'}</span>
                </Tooltip>
            ),
        },
        {
            title: 'AI 回答',
            dataIndex: 'message_text',
            ellipsis: true,
            width: 400,
            render: (dom, entity) => (
                <Tooltip title={entity.message_text} placement="topLeft" color="#87d068">
                    <span style={{ cursor: 'pointer' }}>{entity.message_text || '-'}</span>
                </Tooltip>
            ),
        },
        {
            title: '时间',
            dataIndex: 'timestamp',
            valueType: 'dateTime',
            width: 180,
            search: false,
        },
        {
            title: '操作',
            valueType: 'option',
            width: 100,
            render: (_, record) => [
                <Popconfirm
                    key="delete"
                    title="确定删除该条反馈吗？"
                    onConfirm={() => handleDelete(record._index)}
                >
                    <Button type="link" danger style={{ padding: 0 }}>删除</Button>
                </Popconfirm>,
            ],
        },
    ];

    return (
        <ProTable<FeedbackItem>
            headerTitle="反馈记录列表"
            actionRef={actionRef}
            rowKey="_index"
            search={{
                labelWidth: 'auto',
            }}
            request={async (params) => {
                const res: any = await adminApi.getFeedbacks({
                    page: params.current || 1,
                    page_size: params.pageSize || 20,
                    keyword: params.user_query || '', // 关键字搜索绑定到 user_query 字段
                    feedback_type: params.feedback === 'all' ? '' : params.feedback,
                });
                if (res.success) {
                    return {
                        data: res.data.items,
                        success: true,
                        total: res.data.total,
                    };
                }
                return { data: [], success: false, total: 0 };
            }}
            columns={columns}
            pagination={{
                pageSize: 20,
                showSizeChanger: true,
            }}
        />
    );
};

export default FeedbackList;
