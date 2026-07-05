import React, { useRef, useState } from 'react';
import { PageContainer, ProTable, ActionType, ProColumns } from '@ant-design/pro-components';
import { Button, message, Popconfirm, Tag, Modal, Form, Input, Select, Space, Divider, Typography, Card } from 'antd';
import { PlusOutlined, DeleteOutlined, SearchOutlined, LinkOutlined, FileTextOutlined } from '@ant-design/icons';
import { knowledgeApi } from '../../api';

const { Text, Paragraph } = Typography;

const KnowledgeList: React.FC = () => {
    const actionRef = useRef<ActionType>(null);
    const [addModalVisible, setAddModalVisible] = useState(false);
    const [addForm] = Form.useForm();
    const [addType, setAddType] = useState('url'); // 'url' | 'text'
    const [submitting, setSubmitting] = useState(false);

    const [searchModalVisible, setSearchModalVisible] = useState(false);
    const [searchQuery, setSearchQuery] = useState('');
    const [searchResults, setSearchResults] = useState<any[]>([]);
    const [searching, setSearching] = useState(false);

    const handleDelete = async (id: string) => {
        try {
            const res = await knowledgeApi.deleteDoc(id);
            if (res.success) {
                message.success('删除成功');
                actionRef.current?.reload();
            } else {
                message.error(res.error || '删除失败');
            }
        } catch (error: any) {
            message.error(error.message || '删除失败');
        }
    };

    const handleAdd = async () => {
        try {
            const values = await addForm.validateFields();
            setSubmitting(true);
            const res = await knowledgeApi.addDoc({
                type: values.type,
                doc_name: values.doc_name,
                url: values.type === 'url' ? values.url : undefined,
                content: values.type === 'text' ? values.content : undefined,
            });

            if (res.success) {
                message.success('添加成功，文档可能需要几分钟进行切分处理');
                setAddModalVisible(false);
                addForm.resetFields();
                actionRef.current?.reload();
            } else {
                message.error(res.error || '上传失败');
            }
        } catch (error: any) {
            if (error.errorFields) return; // 校验失败
            message.error(error.message || '上传失败');
        } finally {
            setSubmitting(false);
        }
    };

    const handleSearchTest = async () => {
        if (!searchQuery.trim()) {
            message.warning('请输入查询词');
            return;
        }
        setSearching(true);
        try {
            const res = await knowledgeApi.searchTest({ query: searchQuery, limit: 5 });
            if (res.success) {
                setSearchResults(res.data.results || []);
                if (res.data.results?.length === 0) {
                    message.info('未匹配到内容');
                }
            } else {
                message.error(res.error || '检索测试失败');
            }
        } catch (error: any) {
            message.error(error.message || '检索测试失败');
        } finally {
            setSearching(false);
        }
    };

    const columns: ProColumns<any>[] = [
        {
            title: '文档名称',
            dataIndex: 'doc_name',
            search: false,
        },
        {
            title: '文档 ID',
            dataIndex: 'doc_id',
            search: false,
            copyable: true,
            ellipsis: true,
            width: 200,
        },
        {
            title: '切片数',
            dataIndex: 'chunk_num',
            search: false,
            width: 100,
        },
        {
            title: '字符数',
            dataIndex: 'char_num',
            search: false,
            width: 100,
        },
        {
            title: '状态',
            dataIndex: 'status',
            search: false,
            width: 120,
            render: (text) => {
                let color = 'default';
                let label = text as string;
                if (text === 'READY' || text === '1') {
                    color = 'success';
                    label = '已就绪';
                } else if (text === 'PROCESSING' || text === '0') {
                    color = 'processing';
                    label = '处理中';
                } else if (text === 'FAILED' || text === '-1') {
                    color = 'error';
                    label = '失败';
                }
                return <Tag color={color}>{label}</Tag>;
            },
        },
        {
            title: '更新时间',
            dataIndex: 'update_time',
            valueType: 'dateTime',
            search: false,
            width: 180,
            renderText: (val) => {
                // 火山引擎有时可能返回的是时间戳(s)，需处理
                const ts = Number(val);
                if (!isNaN(ts) && ts > 0) {
                    return new Date(ts > 1e11 ? ts : ts * 1000).toLocaleString();
                }
                return val;
            }
        },
        {
            title: '操作',
            valueType: 'option',
            width: 120,
            render: (text, record, _, action) => [
                <Popconfirm
                    key="delete"
                    title="确定删除此文档吗？"
                    description="删除后，相关的知识片段将不再被检索到"
                    onConfirm={() => handleDelete(record.doc_id)}
                >
                    <Button type="link" danger icon={<DeleteOutlined />}>
                        删除
                    </Button>
                </Popconfirm>,
            ],
        },
    ];

    return (
        <PageContainer>
            <ProTable
                columns={columns}
                actionRef={actionRef}
                cardBordered
                request={async (params) => {
                    const res = await knowledgeApi.getDocs({
                        offset: ((params.current || 1) - 1) * (params.pageSize || 20),
                        limit: params.pageSize || 20,
                    });
                    return {
                        data: res.data?.docs || [],
                        success: res.success,
                        total: res.data?.total || 0,
                    };
                }}
                rowKey="doc_id"
                search={false}
                pagination={{
                    pageSize: 20,
                }}
                dateFormatter="string"
                headerTitle="RAG 知识库文档管理"
                toolBarRender={() => [
                    <Button
                        key="search"
                        icon={<SearchOutlined />}
                        onClick={() => {
                            setSearchQuery('');
                            setSearchResults([]);
                            setSearchModalVisible(true);
                        }}
                    >
                        检索测试
                    </Button>,
                    <Button
                        key="add"
                        icon={<PlusOutlined />}
                        type="primary"
                        onClick={() => {
                            setAddType('url');
                            addForm.resetFields();
                            addForm.setFieldsValue({ type: 'url' });
                            setAddModalVisible(true);
                        }}
                    >
                        添加文档
                    </Button>,
                ]}
            />

            {/* 添加文档弹窗 */}
            <Modal
                title="添加文档至知识库"
                open={addModalVisible}
                onOk={handleAdd}
                confirmLoading={submitting}
                onCancel={() => setAddModalVisible(false)}
                destroyOnClose
                width={600}
            >
                <Form
                    form={addForm}
                    layout="vertical"
                    initialValues={{ type: 'url' }}
                    onValuesChange={(changed) => {
                        if (changed.type) {
                            setAddType(changed.type);
                        }
                    }}
                >
                    <Form.Item name="type" label="添加方式">
                        <Select options={[
                            { label: '🔗 从 URL 链接导入', value: 'url' },
                            { label: '📝 直接输入纯文本', value: 'text' },
                        ]} />
                    </Form.Item>

                    <Form.Item
                        name="doc_name"
                        label="文档名称"
                        rules={[{ required: addType === 'text', message: '请输入文档名称' }]}
                        tooltip={addType === 'url' ? '不填将自动获取网页标题' : '纯文本必填'}
                    >
                        <Input placeholder="输入便于管理识别的文档名称" />
                    </Form.Item>

                    {addType === 'url' ? (
                        <Form.Item
                            name="url"
                            label="文档 URL"
                            rules={[
                                { required: true, message: '请输入文档 URL' },
                                { type: 'url', message: '请输入有效的网址' }
                            ]}
                        >
                            <Input placeholder="https://..." addonBefore={<LinkOutlined />} />
                        </Form.Item>
                    ) : (
                        <Form.Item
                            name="content"
                            label="文本内容"
                            rules={[{ required: true, message: '请输入要作为知识库的文本内容' }]}
                        >
                            <Input.TextArea
                                rows={8}
                                placeholder="在这里输入或粘贴文本内容..."
                            />
                        </Form.Item>
                    )}
                </Form>
            </Modal>

            {/* 检索测试弹窗 */}
            <Modal
                title="RAG 检索效果预览"
                open={searchModalVisible}
                footer={null}
                onCancel={() => setSearchModalVisible(false)}
                width={700}
                destroyOnClose
            >
                <Space.Compact style={{ width: '100%', marginBottom: 16 }}>
                    <Input
                        placeholder="输入用户可能会问的问题进行查询"
                        value={searchQuery}
                        onChange={(e) => setSearchQuery(e.target.value)}
                        onPressEnter={handleSearchTest}
                        allowClear
                    />
                    <Button type="primary" onClick={handleSearchTest} loading={searching}>
                        测试检索
                    </Button>
                </Space.Compact>

                {searchResults.length > 0 && (
                    <div style={{ maxHeight: '60vh', overflowY: 'auto' }}>
                        <Typography.Title level={5}>召回片段片段 ({searchResults.length} 条)</Typography.Title>
                        {searchResults.map((item, index) => (
                            <Card
                                key={index}
                                size="small"
                                style={{ marginBottom: 16 }}
                                title={
                                    <Space>
                                        <Text strong>#{index + 1}</Text>
                                        <Tag color="blue">Score: {item.score ? item.score.toFixed(3) : 'N/A'}</Tag>
                                        <Text type="secondary" style={{ fontSize: 12 }}>{item.doc_name}</Text>
                                    </Space>
                                }
                            >
                                <Paragraph ellipsis={{ rows: 5, expandable: true, symbol: '展开全文' }}>
                                    {item.content}
                                </Paragraph>
                            </Card>
                        ))}
                    </div>
                )}
            </Modal>
        </PageContainer>
    );
};

export default KnowledgeList;
