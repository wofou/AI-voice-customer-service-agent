import React, { useRef } from 'react';
import { ProTable, ActionType, ProColumns } from '@ant-design/pro-components';
import { adminApi } from '../../api';
import { message, Switch, InputNumber } from 'antd';

const UserList: React.FC = () => {
    const actionRef = useRef<ActionType>(null);

    const handleUpdate = async (id: number, field: string, value: any) => {
        try {
            const res: any = await adminApi.updateUser(id, { [field]: value });
            if (res.success) {
                message.success('修改成功');
                actionRef.current?.reload();
            }
        } catch (e) {
            // 错误内部 axios 拦截兜着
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
            title: '手机号',
            dataIndex: 'phone',
            copyable: true,
            // 启用搜索传入 keyword
            search: {
                transform: (value) => ({ keyword: value })
            }
        },
        {
            title: '昵称',
            dataIndex: 'nickname',
            search: false,
        },
        {
            title: '管理员权限',
            dataIndex: 'is_admin',
            search: false,
            render: (_, record) => (
                <Switch
                    checked={record.is_admin}
                    onChange={(val) => handleUpdate(record.id, 'is_admin', val)}
                    checkedChildren="是"
                    unCheckedChildren="否"
                />
            ),
        },
        {
            title: '账号状态',
            dataIndex: 'status',
            search: false,
            render: (_, record) => {
                const isBanned = record.status === 'banned';
                return (
                    <Switch
                        checked={!isBanned}
                        onChange={(val) => handleUpdate(record.id, 'status', val ? 'active' : 'banned')}
                        checkedChildren="正常"
                        unCheckedChildren="封禁"
                    />
                )
            },
        },
        {
            title: '每日轮次配额',
            dataIndex: 'daily_limit',
            search: false,
            render: (_, record) => (
                <InputNumber
                    min={0}
                    defaultValue={record.daily_limit}
                    placeholder="全局默认"
                    onBlur={(e) => {
                        const val = e.target.value;
                        if (val !== String(record.daily_limit)) {
                            handleUpdate(record.id, 'daily_limit', val ? Number(val) : null);
                        }
                    }}
                    onPressEnter={(e: any) => {
                        const val = e.target.value;
                        if (val !== String(record.daily_limit)) {
                            handleUpdate(record.id, 'daily_limit', val ? Number(val) : null);
                        }
                    }}
                />
            ),
        },
        {
            title: '注册时间',
            dataIndex: 'created_at',
            valueType: 'dateTime',
            search: false,
        },
    ];

    return (
        <div style={{ padding: 24, background: '#f5f5f5', minHeight: '100%' }}>
            <ProTable<any>
                headerTitle="用户列表"
                actionRef={actionRef}
                rowKey="id"
                // 将 params 转换为后端要求的 keyword, page, page_size
                request={async (params) => {
                    const { current, pageSize, keyword } = params as any;
                    try {
                        const res: any = await adminApi.getUsers({
                            page: current,
                            page_size: pageSize,
                            keyword: keyword,
                        });
                        if (res.success && res.data) {
                            return {
                                data: res.data.items,
                                success: true,
                                total: res.data.total,
                            };
                        }
                    } catch (e) {
                        console.error('get user list error:', e)
                    }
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
        </div>
    );
};

export default UserList;
