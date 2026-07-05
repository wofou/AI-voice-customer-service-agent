import React, { useState, useEffect } from 'react';
import { PageContainer } from '@ant-design/pro-components';
import {
  Card, Table, Tag, Button, Space, Modal, Form, Input, Select,
  Switch, InputNumber, message, Popconfirm, Empty, Tooltip,
} from 'antd';
import { Plus, Shield, Pencil, Trash2 } from 'lucide-react';
import { businessFactApi } from '../../api';

const { TextArea } = Input;
const { Option } = Select;

// 意图选项
const INTENT_OPTIONS = [
  { value: 'ALL', label: '🌐 所有场景', color: 'geekblue' },
  { value: 'pricing', label: '💰 价格咨询', color: 'gold' },
  { value: 'policy', label: '📋 退款售后', color: 'orange' },
  { value: 'course_info', label: '📚 课程信息', color: 'blue' },
  { value: 'career', label: '💼 就业前景', color: 'green' },
  { value: 'case_study', label: '🏆 学员案例', color: 'magenta' },
  { value: 'learning', label: '📖 学习方式', color: 'cyan' },
  { value: 'background', label: '🎯 转行背景', color: 'purple' },
];

const INTENT_MAP = Object.fromEntries(INTENT_OPTIONS.map(o => [o.value, o]));

const BusinessFacts: React.FC = () => {
  const [facts, setFacts] = useState<any[]>([]);
  const [loading, setLoading] = useState(false);
  const [modalOpen, setModalOpen] = useState(false);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [form] = Form.useForm();

  const fetchList = async () => {
    setLoading(true);
    try {
      const res = await businessFactApi.getList();
      const data = res.data || res;
      setFacts(data.items || []);
    } catch {
      message.error('加载失败');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { fetchList(); }, []);

  const openCreate = () => {
    setEditingId(null);
    form.resetFields();
    form.setFieldsValue({ intent: 'ALL', priority: 0, is_active: true });
    setModalOpen(true);
  };

  const openEdit = (record: any) => {
    setEditingId(record.id);
    form.setFieldsValue(record);
    setModalOpen(true);
  };

  const handleSubmit = async () => {
    try {
      const values = await form.validateFields();
      if (editingId) {
        await businessFactApi.update(editingId, values);
        message.success('更新成功');
      } else {
        await businessFactApi.create(values);
        message.success('创建成功');
      }
      setModalOpen(false);
      fetchList();
    } catch (e: any) {
      if (e?.errorFields) return; // 表单验证失败
      message.error('操作失败');
    }
  };

  const handleDelete = async (id: number) => {
    try {
      await businessFactApi.delete(id);
      message.success('已删除');
      fetchList();
    } catch {
      message.error('删除失败');
    }
  };

  const handleToggle = async (id: number, checked: boolean) => {
    try {
      await businessFactApi.update(id, { is_active: checked });
      message.success(checked ? '已启用' : '已禁用');
      fetchList();
    } catch {
      message.error('操作失败');
    }
  };

  const columns = [
    {
      title: '生效意图',
      dataIndex: 'intent',
      width: 130,
      render: (v: string) => {
        const opt = INTENT_MAP[v];
        return <Tag color={opt?.color || 'default'}>{opt?.label || v}</Tag>;
      },
      filters: INTENT_OPTIONS.map(o => ({ text: o.label, value: o.value })),
      onFilter: (value: any, record: any) => record.intent === value,
    },
    {
      title: '标题',
      dataIndex: 'title',
      width: 200,
      render: (v: string) => <strong>{v}</strong>,
    },
    {
      title: '事实内容',
      dataIndex: 'content',
      ellipsis: true,
      render: (v: string) => (
        <Tooltip title={v}>
          <span style={{ color: '#1677ff' }}>{v}</span>
        </Tooltip>
      ),
    },
    {
      title: '优先级',
      dataIndex: 'priority',
      width: 80,
      sorter: (a: any, b: any) => a.priority - b.priority,
    },
    {
      title: '状态',
      dataIndex: 'is_active',
      width: 80,
      render: (v: boolean, r: any) => (
        <Switch
          checked={v}
          size="small"
          onChange={(checked) => handleToggle(r.id, checked)}
        />
      ),
    },
    {
      title: '更新时间',
      dataIndex: 'updated_at',
      width: 160,
      render: (v: string) => v ? new Date(v).toLocaleString('zh-CN') : '',
    },
    {
      title: '操作',
      width: 120,
      render: (_: any, r: any) => (
        <Space>
          <Button
            type="link"
            size="small"
            icon={<Pencil size={14} />}
            onClick={() => openEdit(r)}
          >
            编辑
          </Button>
          <Popconfirm title="确认删除？" onConfirm={() => handleDelete(r.id)}>
            <Button type="link" size="small" danger icon={<Trash2 size={14} />}>
              删除
            </Button>
          </Popconfirm>
        </Space>
      ),
    },
  ];

  return (
    <PageContainer
      title="关键业务事实"
      subTitle="优先级高于知识库，用于纠正过时/错误内容"
    >
      <Card
        title={
          <Space>
            <Shield size={16} />
            <span>事实列表（{facts.filter(f => f.is_active).length} 条生效中）</span>
          </Space>
        }
        extra={
          <Button type="primary" icon={<Plus size={16} />} onClick={openCreate}>
            新增事实
          </Button>
        }
      >
        <Table
          dataSource={facts}
          rowKey="id"
          columns={columns}
          loading={loading}
          size="middle"
          pagination={false}
          locale={{ emptyText: <Empty description="暂无关键事实，点击右上角添加" /> }}
        />
      </Card>

      <Modal
        title={editingId ? '编辑事实' : '新增事实'}
        open={modalOpen}
        onOk={handleSubmit}
        onCancel={() => setModalOpen(false)}
        width={600}
        destroyOnClose
      >
        <Form form={form} layout="vertical" style={{ marginTop: 16 }}>
          <Form.Item
            name="intent"
            label="生效意图"
            rules={[{ required: true }]}
            tooltip="选择此事实在哪个意图场景下注入。ALL = 所有场景都注入"
          >
            <Select>
              {INTENT_OPTIONS.map(o => (
                <Option key={o.value} value={o.value}>{o.label}</Option>
              ))}
            </Select>
          </Form.Item>

          <Form.Item
            name="title"
            label="标题"
            rules={[{ required: true, message: '请输入标题' }]}
            tooltip="管理用标题，不会注入到 AI 回答中"
          >
            <Input placeholder="如：退款政策" />
          </Form.Item>

          <Form.Item
            name="content"
            label="事实内容"
            rules={[{ required: true, message: '请输入事实内容' }]}
            tooltip="这段文字会以【已确认官方事实】的身份注入 AI 上下文，优先级高于知识库"
          >
            <TextArea
              rows={4}
              placeholder="如：购买课程后 7 天内可无理由退款，前提是观看课程不超过 100 节。超出则不支持退款。"
            />
          </Form.Item>

          <Space>
            <Form.Item name="priority" label="优先级">
              <InputNumber min={0} max={100} style={{ width: 120 }} />
            </Form.Item>
            <Form.Item name="is_active" label="启用" valuePropName="checked">
              <Switch />
            </Form.Item>
          </Space>
        </Form>
      </Modal>
    </PageContainer>
  );
};

export default BusinessFacts;
