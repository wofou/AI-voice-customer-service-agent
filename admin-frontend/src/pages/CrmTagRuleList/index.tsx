import React, { useRef, useState } from 'react';
import { PageContainer, ProTable, ActionType, ProColumns } from '@ant-design/pro-components';
import { Button, message, Popconfirm, Tag, Space, Modal, Form, Input, Select, InputNumber, Switch } from 'antd';
import { PlusOutlined, EditOutlined, DeleteOutlined } from '@ant-design/icons';
import { getTagRules, createTagRule, updateTagRule, deleteTagRule, TagRule } from '@/api/crm';

const RuleModal: React.FC<{
    visible: boolean;
    onCancel: () => void;
    onSuccess: () => void;
    initialValues?: Partial<TagRule>;
}> = ({ visible, onCancel, onSuccess, initialValues }) => {
    const [form] = Form.useForm();
    const [loading, setLoading] = useState(false);
    const ruleType = Form.useWatch('rule_type', form);

    const handleSubmit = async () => {
        try {
            const values = await form.validateFields();
            setLoading(true);
            
            // 组装 config_json
            let config_json = {};
            if (values.rule_type === 'keyword') {
                config_json = {
                    keywords: values.keywords?.split(/[,\n，]+/).map((k: string) => k.trim()).filter(Boolean) || [],
                    min_hits: values.min_hits || 1
                };
            } else if (values.rule_type === 'llm') {
                config_json = {
                    prompt_template: values.prompt_template
                };
            }
            
            const payload = {
                ...values,
                config_json,
            };
            
            delete payload.keywords;
            delete payload.min_hits;
            delete payload.prompt_template;

            if (initialValues?.id) {
                await updateTagRule(initialValues.id, payload);
                message.success('更新成功');
            } else {
                await createTagRule(payload);
                message.success('创建成功');
            }
            onSuccess();
        } catch (error: any) {
            console.error('Submit error:', error);
            if (error.errorFields) return;
            message.error(error.message || '操作失败');
        } finally {
            setLoading(false);
        }
    };

    // 格式化初始回显
    const getInitialValues = () => {
        if (!initialValues) return { rule_type: 'keyword', is_active: true, priority: 0 };
        const vals: any = { ...initialValues };
        if (vals.config_json) {
            if (vals.rule_type === 'keyword') {
                vals.keywords = (vals.config_json.keywords || []).join('\n');
                vals.min_hits = vals.config_json.min_hits || 1;
            } else if (vals.rule_type === 'llm') {
                vals.prompt_template = vals.config_json.prompt_template || '';
            }
        }
        return vals;
    };

    return (
        <Modal
            title={initialValues?.id ? '编辑标签规则' : '新建标签规则'}
            open={visible}
            onCancel={onCancel}
            onOk={handleSubmit}
            confirmLoading={loading}
            width={600}
            destroyOnClose
        >
            <Form
                form={form}
                layout="vertical"
                initialValues={getInitialValues()}
            >
                <Form.Item name="tag_name" label="命中标签名" rules={[{ required: true, message: '请输入标签名' }]}>
                    <Input placeholder="例如：AI助手机构" />
                </Form.Item>
                <Form.Item name="rule_type" label="规则判定机制" rules={[{ required: true }]}>
                    <Select>
                        <Select.Option value="keyword">关键词匹配 (极速，匹配对话字眼)</Select.Option>
                        <Select.Option value="llm">AI 分类判定 (调用大模型深度分析语义)</Select.Option>
                    </Select>
                </Form.Item>

                {/* 关键词配置区 */}
                {ruleType === 'keyword' && (
                    <div style={{ background: '#fafafa', padding: 12, marginBottom: 16, borderRadius: 6 }}>
                        <Form.Item name="keywords" label="触发关键词 (逗号或换行分隔)" rules={[{ required: true }]}>
                            <Input.TextArea rows={3} placeholder="例如：AI助手, 加盟, 合作" />
                        </Form.Item>
                        <Form.Item name="min_hits" label="最少命中词数">
                            <InputNumber min={1} style={{ width: 120 }} />
                        </Form.Item>
                    </div>
                )}

                {/* LLM 配置区 */}
                {ruleType === 'llm' && (
                    <div style={{ background: '#fafafa', padding: 12, marginBottom: 16, borderRadius: 6 }}>
                        <Form.Item name="prompt_template" label="自定义 Prompt (留空使用默认分类要求)">
                            <Input.TextArea rows={4} placeholder="覆盖默认分类逻辑。可用变量：{tag_name}, {conversation_text}" />
                        </Form.Item>
                    </div>
                )}

                <Form.Item name="description" label="规则描述">
                    <Input.TextArea rows={2} />
                </Form.Item>
                
                <Space size="large">
                    <Form.Item name="priority" label="匹配优先级" tooltip="数字越大越优先判定">
                        <InputNumber style={{ width: 120 }} />
                    </Form.Item>
                    <Form.Item name="is_active" label="开启状态" valuePropName="checked">
                        <Switch />
                    </Form.Item>
                </Space>
            </Form>
        </Modal>
    );
};


const CrmTagRuleList: React.FC = () => {
    const actionRef = useRef<ActionType>(null);
    const [modalVisible, setModalVisible] = useState(false);
    const [currentRow, setCurrentRow] = useState<Partial<TagRule> | undefined>(undefined);

    const columns: ProColumns<TagRule>[] = [
        { title: 'ID', dataIndex: 'id', width: 60, search: false },
        { title: '标签名称', dataIndex: 'tag_name', width: 150,
          render: (_) => <Tag color="blue">{_}</Tag>
        },
        { title: '匹配机制', dataIndex: 'rule_type', width: 120, search: false,
          render: (_, record) => (
             record.rule_type === 'keyword' ? <Tag color="green">关键词</Tag> : <Tag color="purple">AI 分类</Tag>
          )
        },
        { title: '规则描述', dataIndex: 'description', ellipsis: true, search: false },
        { title: '优先级', dataIndex: 'priority', width: 80, search: false },
        { title: '状态', dataIndex: 'is_active', width: 100, search: false,
          render: (_, record) => (
               record.is_active ? <Tag color="success">启用</Tag> : <Tag color="default">停用</Tag>
          )
        },
        { title: '创建时间', dataIndex: 'created_at', valueType: 'dateTime', width: 160, search: false },
        {
            title: '操作',
            valueType: 'option',
            width: 150,
            render: (_, record) => [
                <a key="edit" onClick={() => {
                    setCurrentRow(record);
                    setModalVisible(true);
                }}><EditOutlined /> 编辑</a>,
                <Popconfirm
                    key="delete"
                    title="确定要删除该规则吗？"
                    onConfirm={async () => {
                        try {
                            await deleteTagRule(record.id);
                            message.success('删除成功');
                            actionRef.current?.reload(true);
                        } catch (e: any) {
                            message.error(e.message || '删除失败');
                        }
                    }}
                >
                    <a style={{ color: 'red' }}><DeleteOutlined /> 删除</a>
                </Popconfirm>,
            ],
        },
    ];

    return (
        <PageContainer title="CRM 标签规则配置" subTitle="配置哪些对话结束后会自动变成跟进线索">
            <ProTable<TagRule>
                columns={columns}
                actionRef={actionRef}
                rowKey="id"
                search={false} // 后端暂未实现搜索过滤
                request={async (params) => {
                    const res = await getTagRules({
                        page: params.current || 1,
                        page_size: params.pageSize || 20,
                    });
                    return {
                        data: res.data.items,
                        success: true,
                        total: res.data.total,
                    };
                }}
                toolBarRender={() => [
                    <Button key="add" type="primary" onClick={() => {
                        setCurrentRow(undefined);
                        setModalVisible(true);
                    }}>
                        <PlusOutlined /> 新建规则
                    </Button>,
                ]}
            />
            {modalVisible && (
                <RuleModal
                    visible={modalVisible}
                    initialValues={currentRow}
                    onCancel={() => {
                        setModalVisible(false);
                        setCurrentRow(undefined);
                    }}
                    onSuccess={() => {
                        setModalVisible(false);
                        setCurrentRow(undefined);
                        actionRef.current?.reload(true);
                    }}
                />
            )}
        </PageContainer>
    );
};

export default CrmTagRuleList;
