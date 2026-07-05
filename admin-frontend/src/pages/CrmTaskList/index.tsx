import React, { useRef } from 'react';
import { PageContainer, ProTable, ActionType, ProColumns } from '@ant-design/pro-components';
import { Tag, Badge, message, Typography, Space, Button } from 'antd';
import { PlayCircleOutlined, CheckCircleOutlined, StopOutlined } from '@ant-design/icons';
import { getTasks, updateTaskStatus, FollowTask } from '@/api/crm';
import dayjs from 'dayjs';
import relativeTime from 'dayjs/plugin/relativeTime';

dayjs.extend(relativeTime);

const { Text } = Typography;

const CrmTaskList: React.FC = () => {
    const actionRef = useRef<ActionType>(null);

    const handleStatusChange = async (id: number, newStatus: string) => {
        try {
            await updateTaskStatus(id, newStatus);
            message.success('流转成功');
            actionRef.current?.reload(true);
        } catch (e: any) {
            message.error(e.message || '流转失败');
        }
    };

    // 渲染优先级标签
    const renderPriority = (p: string) => {
        const colorMap: Record<string, string> = {
            low: 'default',
            medium: 'blue',
            high: 'orange',
            urgent: 'red'
        };
        const textMap: Record<string, string> = {
            low: '低',
            medium: '中',
            high: '高',
            urgent: '紧急'
        };
        return <Tag color={colorMap[p] || 'default'}>{textMap[p] || p}</Tag>;
    };

    // 渲染过期状态 SLA
    const renderSla = (due_at: string | null, status: string) => {
        if (!due_at) return <Text type="secondary">-</Text>;
        if (status === 'done' || status === 'cancelled') {
            return <Text type="secondary">已结束</Text>;
        }

        const isOverdue = dayjs().isAfter(dayjs(due_at));
        const color = isOverdue ? 'red' : 'green';
        const displayLabel = isOverdue ? '已逾期' : '剩余';
        return (
            <Space direction="vertical" size={0}>
                <Text style={{ color, fontSize: 13, fontWeight: isOverdue ? 'bold' : 'normal' }}>
                    {displayLabel} {dayjs(due_at).fromNow(true)}
                </Text>
                <Text type="secondary" style={{ fontSize: 12 }}>截止: {dayjs(due_at).format('MM-DD HH:mm')}</Text>
            </Space>
        );
    };

    const columns: ProColumns<FollowTask>[] = [
        {
            title: '任务ID',
            dataIndex: 'id',
            width: 80,
            search: false,
        },
        {
            title: '任务标题',
            dataIndex: 'title',
            width: 250,
            search: false,
        },
        {
            title: '任务描述',
            dataIndex: 'description',
            ellipsis: true,
            search: false,
        },
        {
            title: '优先级',
            dataIndex: 'priority',
            width: 100,
            valueType: 'select',
            valueEnum: {
                urgent: { text: '紧急 (Urgent)' },
                high:   { text: '高 (High)' },
                medium: { text: '中 (Medium)' },
                low:    { text: '低 (Low)' },
            },
            render: (_, record) => renderPriority(record.priority)
        },
        {
            title: 'SLA 倒计时',
            dataIndex: 'due_at',
            width: 150,
            search: false,
            render: (_, record) => renderSla(record.due_at, record.status)
        },
        {
            title: '状态',
            dataIndex: 'status',
            width: 120,
            valueType: 'select',
            valueEnum: {
                todo: { text: '待处理', status: 'Default' },
                in_progress: { text: '跟进中', status: 'Processing' },
                done: { text: '已成单/完结', status: 'Success' },
                cancelled: { text: '已取消', status: 'Error' },
            },
        },
        {
            title: '创建时间',
            dataIndex: 'created_at',
            valueType: 'dateTime',
            width: 160,
            search: false,
            hideInTable: true, // 仅在展开或不需要首屏时展示，防列太多
        },
        {
            title: '操作',
            valueType: 'option',
            width: 240,
            render: (_, record) => {
                const actions = [];
                if (record.status === 'todo') {
                    actions.push(
                        <Button key="start" type="link" size="small" icon={<PlayCircleOutlined />} onClick={() => handleStatusChange(record.id, 'in_progress')}>
                            开始跟进
                        </Button>
                    );
                }
                if (record.status === 'in_progress') {
                    actions.push(
                        <Button key="done" type="link" size="small" style={{ color: '#52c41a' }} icon={<CheckCircleOutlined />} onClick={() => handleStatusChange(record.id, 'done')}>
                            标记完单
                        </Button>
                    );
                }
                if (record.status !== 'done' && record.status !== 'cancelled') {
                    actions.push(
                        <Button key="cancel" type="link" danger size="small" icon={<StopOutlined />} onClick={() => handleStatusChange(record.id, 'cancelled')}>
                            取消跟进
                        </Button>
                    );
                }
                return actions.length ? <Space>{actions}</Space> : <Text type="secondary">无</Text>;
            },
        },
    ];

    return (
        <PageContainer title="销售跟进任务大厅">
            <ProTable<FollowTask>
                columns={columns}
                actionRef={actionRef}
                rowKey="id"
                request={async (params) => {
                    const res = await getTasks({
                        page: params.current || 1,
                        page_size: params.pageSize || 20,
                        priority: params.priority,
                        status: params.status,
                    });
                    return {
                        data: res.data.items,
                        success: true,
                        total: res.data.total,
                    };
                }}
            />
        </PageContainer>
    );
};

export default CrmTaskList;
