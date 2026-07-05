import React, { useRef } from 'react';
import { PageContainer, ProTable, ActionType, ProColumns } from '@ant-design/pro-components';
import { Tag, Badge, message, Modal, Typography } from 'antd';
import { InfoCircleOutlined, CheckCircleOutlined, CloseCircleOutlined } from '@ant-design/icons';
import { getLeads, updateLeadStatus, Lead } from '@/api/crm';

const { Paragraph, Text } = Typography;

const CrmLeadList: React.FC = () => {
    const actionRef = useRef<ActionType>(null);

    // 处理状态流转
    const handleStatusChange = async (id: number, newStatus: string) => {
        try {
            await updateLeadStatus(id, newStatus);
            message.success('状态更新成功');
            actionRef.current?.reload(true);
        } catch (e: any) {
            message.error(e.message || '状态更新失败');
        }
    };

    // 查看线索证据详情
    const showEvidenceModal = (record: Lead) => {
        Modal.info({
            title: `线索凭据 #${record.id}`,
            width: 600,
            content: (
                <div style={{ marginTop: 24 }}>
                    <div style={{ marginBottom: 16 }}>
                        <Text strong>命中标签：</Text>
                        {record.tags?.map(t => <Tag color="blue" key={t}>{t}</Tag>)}
                    </div>
                    <div style={{ marginBottom: 16 }}>
                        <Text strong>AI 提取摘要：</Text>
                        <Paragraph
                            style={{ background: '#f5f5f5', padding: 12, borderRadius: 6, marginTop: 8 }}
                        >
                            {record.summary || '无摘要'}
                        </Paragraph>
                    </div>
                    <div>
                        <Text strong>判定依据 (Evidence)：</Text>
                        <Paragraph
                            style={{ background: '#e6f7ff', padding: 12, borderRadius: 6, marginTop: 8 }}
                        >
                            {record.evidence || '无具体依据'}
                        </Paragraph>
                    </div>
                    {record.rule_snapshot && (
                        <div style={{ marginTop: 16 }}>
                            <Text type="secondary" style={{ fontSize: 12 }}>
                                规则快照: {JSON.stringify(record.rule_snapshot)}
                            </Text>
                        </div>
                    )}
                </div>
            ),
            okText: '好的',
        });
    };

    const columns: ProColumns<Lead>[] = [
        {
            title: '线索ID',
            dataIndex: 'id',
            width: 80,
            search: false,
        },
        {
            title: '关联用户',
            dataIndex: 'user_id',
            width: 100,
            search: false,
            render: (_) => _ ? `UID: ${_}` : <Text type="secondary">游客</Text>
        },
        {
            title: '命中标签',
            dataIndex: 'tag', // 查询参数字段
            width: 200,
            render: (_, record) => (
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
                    {record.tags?.map(t => <Tag color="blue" key={t}>{t}</Tag>)}
                </div>
            )
        },
        {
            title: '摘要',
            dataIndex: 'summary',
            ellipsis: true,
            search: false,
        },
        {
            title: '来源',
            dataIndex: 'source',
            width: 100,
            search: false,
            render: (_) => <Tag>{_}</Tag>
        },
        {
            title: '状态',
            dataIndex: 'status',
            width: 120,
            valueType: 'select',
            valueEnum: {
                pending: { text: '待确认', status: 'Processing' },
                confirmed: { text: '已确认有效', status: 'Success' },
                rejected: { text: '无效线索', status: 'Error' },
            },
        },
        {
            title: '沉淀时间',
            dataIndex: 'created_at',
            valueType: 'dateTime',
            width: 160,
            search: false,
        },
        {
            title: '操作',
            valueType: 'option',
            width: 220,
            render: (_, record) => [
                <a key="view" onClick={() => showEvidenceModal(record)}>
                    <InfoCircleOutlined /> 证据详情
                </a>,
                record.status === 'pending' && (
                    <a key="confirm" style={{ color: '#52c41a' }} onClick={() => handleStatusChange(record.id, 'confirmed')}>
                        <CheckCircleOutlined /> 确认转交
                    </a>
                ),
                record.status === 'pending' && (
                    <a key="reject" style={{ color: '#ff4d4f' }} onClick={() => handleStatusChange(record.id, 'rejected')}>
                        <CloseCircleOutlined /> 无效标记
                    </a>
                ),
            ],
        },
    ];

    return (
        <PageContainer title="线索库池">
            <ProTable<Lead>
                columns={columns}
                actionRef={actionRef}
                rowKey="id"
                request={async (params) => {
                    const res = await getLeads({
                        page: params.current || 1,
                        page_size: params.pageSize || 20,
                        tag: params.tag,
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

export default CrmLeadList;
