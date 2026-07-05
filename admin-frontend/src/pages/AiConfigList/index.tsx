import React, { useRef } from 'react';
import { Button, message, Popconfirm, Space, Tag } from 'antd';
import { ProTable, ActionType, ProColumns } from '@ant-design/pro-components';
import { aiConfigApi } from '../../api';
import { useNavigate } from 'react-router-dom';

const AiConfigList: React.FC = () => {
    const actionRef = useRef<ActionType>(null);
    const navigate = useNavigate();

    const handleDelete = async (id: number) => {
        try {
            const res: any = await aiConfigApi.delete(id);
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

    const handleSetDefault = async (id: number) => {
        try {
            const res: any = await aiConfigApi.setDefault(id);
            if (res.success) {
                message.success(res.message || '设置成功');
                actionRef.current?.reload();
            } else {
                message.error(res.error || '设置失败');
            }
        } catch (error) {
            console.error(error);
            message.error('设置操作异常');
        }
    };

    const columns: ProColumns<any>[] = [
        {
            title: 'ID',
            dataIndex: 'id',
            width: 80,
            search: false,
        },
        {
            title: '场景标识',
            dataIndex: 'scene_id',
            width: 150,
        },
        {
            title: '场景名称',
            dataIndex: 'name',
            width: 150,
        },
        {
            title: 'TTS 音色',
            dataIndex: 'tts_voice',
            width: 150,
            search: false,
        },
        {
            title: '状态',
            dataIndex: 'is_active',
            width: 100,
            search: false,
            render: (dom, entity) => (
                <Tag color={entity.is_active ? 'success' : 'default'}>
                    {entity.is_active ? '已启用' : '已停用'}
                </Tag>
            ),
        },
        {
            title: '默认场景',
            dataIndex: 'is_default',
            width: 100,
            search: false,
            render: (dom, entity) => (
                entity.is_default ? <Tag color="blue">当前默认</Tag> : null
            ),
        },
        {
            title: '操作',
            valueType: 'option',
            width: 180,
            render: (_, record) => [
                <a key="edit" onClick={() => navigate(`/ai-config/edit/${record.id}`)}>
                    配置
                </a>,
                !record.is_default && (
                    <Popconfirm
                        key="default"
                        title="确定将此场景设为默认吗？"
                        onConfirm={() => handleSetDefault(record.id)}
                    >
                        <a style={{ color: '#1890ff' }}>设为默认</a>
                    </Popconfirm>
                ),
                !record.is_default && (
                    <Popconfirm
                        key="delete"
                        title="确定删除该场景吗？"
                        onConfirm={() => handleDelete(record.id)}
                    >
                        <a style={{ color: '#ff4d4f' }}>删除</a>
                    </Popconfirm>
                ),
            ].filter(Boolean),
        },
    ];

    return (
        <ProTable
            headerTitle="AI 场景配置列表"
            actionRef={actionRef}
            rowKey="id"
            search={false}  // 目前列表少，直接不展示上方搜索表单
            toolBarRender={() => [
                <Button key="button" type="primary" onClick={() => navigate('/ai-config/new')}>
                    新建场景
                </Button>,
            ]}
            request={async () => {
                const res: any = await aiConfigApi.getList();
                if (res.success) {
                    return {
                        data: res.data,
                        success: true,
                        total: res.data.length,
                    };
                }
                return { data: [], success: false, total: 0 };
            }}
            columns={columns}
            pagination={{
                pageSize: 20,
            }}
        />
    );
};

export default AiConfigList;
