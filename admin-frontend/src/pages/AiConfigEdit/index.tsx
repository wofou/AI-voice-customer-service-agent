import React, { useEffect, useState } from 'react';
import { message, Card, Spin, Upload, Input, Button, Space, Avatar } from 'antd';
import { UploadOutlined, PictureOutlined } from '@ant-design/icons';
import {
    ProForm,
    ProFormText,
    ProFormTextArea,
    ProFormSwitch,
    ProFormSlider,
    ProFormDigit,
    ProFormSelect
} from '@ant-design/pro-components';
import { useNavigate, useParams } from 'react-router-dom';
import { aiConfigApi } from '../../api';

const AiConfigEdit: React.FC = () => {
    const navigate = useNavigate();
    const { id } = useParams<{ id: string }>();
    const isEdit = !!id;
    const [loading, setLoading] = useState(isEdit);
    const [initialValues, setInitialValues] = useState<any>({});
    // Bot 头像 URL（独立管理，不走 ProFormText）
    const [iconUrl, setIconUrl] = useState('');
    const [uploading, setUploading] = useState(false);

    useEffect(() => {
        if (isEdit) {
            loadData();
        }
    }, [id]);

    const loadData = async () => {
        try {
            const res: any = await aiConfigApi.getDetail(Number(id));
            if (res.success) {
                setInitialValues(res.data);
                setIconUrl(res.data.icon || '');
            } else {
                message.error(res.error || '获取详情失败');
                navigate('/ai-configs');
            }
        } catch (error) {
            console.error(error);
            message.error('请求异常');
        } finally {
            setLoading(false);
        }
    };

    /** 处理图片上传到 TOS */
    const handleUpload = async (file: File) => {
        // 前端校验
        if (!file.type.startsWith('image/')) {
            message.error('只允许上传图片文件');
            return false;
        }
        if (file.size > 5 * 1024 * 1024) {
            message.error('图片不能超过 5MB');
            return false;
        }

        setUploading(true);
        try {
            const res: any = await aiConfigApi.uploadImage(file, 'bot-icons');
            if (res.success) {
                setIconUrl(res.data.url);
                message.success('头像上传成功');
            } else {
                message.error(res.error || '上传失败');
            }
        } catch (error) {
            console.error(error);
            message.error('上传异常');
        } finally {
            setUploading(false);
        }
        return false; // 阻止 antd Upload 自动上传
    };

    const handleFinish = async (values: any) => {
        try {
            // 将 iconUrl 注入到提交数据中
            const submitData = { ...values, icon: iconUrl || null };

            let res: any;
            if (isEdit) {
                res = await aiConfigApi.update(Number(id), submitData);
            } else {
                res = await aiConfigApi.create(submitData);
            }

            if (res.success) {
                message.success('保存成功');
                navigate('/ai-configs');
            } else {
                message.error(res.error || '保存失败');
            }
        } catch (error) {
            console.error(error);
            message.error('请求异常');
        }
    };

    if (loading) {
        return (
            <div style={{ padding: 24, textAlign: 'center' }}>
                <Spin size="large" />
            </div>
        );
    }

    return (
        <Card title={isEdit ? '编辑 AI 场景' : '新建 AI 场景'} bordered={false} style={{ margin: 24 }}>
            <ProForm
                initialValues={initialValues}
                onFinish={handleFinish}
                layout="vertical"
                grid={true}
                rowProps={{
                    gutter: [16, 0],
                }}
            >
                <ProFormText
                    name="scene_id"
                    label="场景标识"
                    rules={[{ required: true, message: '请输入唯一场景标识' }]}
                    placeholder="如: default, tech_support"
                    colProps={{ span: 8 }}
                    disabled={isEdit} // 创建后不允许修改标识，避免混乱
                />
                <ProFormText
                    name="name"
                    label="场景名称"
                    rules={[{ required: true, message: '请输入场景展现名称' }]}
                    placeholder="如: AI助手"
                    colProps={{ span: 8 }}
                />
                <ProFormText
                    name="bot_name"
                    label="机器人标识"
                    rules={[{ required: true, message: '请输入机器人标识' }]}
                    placeholder="如: AiAgent"
                    initialValue="AiAgent"
                    colProps={{ span: 8 }}
                />

                {/* Bot 头像：上传 + 手动输入 URL 联动 */}
                <ProForm.Item
                    label="Bot 头像"
                    colProps={{ span: 12 }}
                >
                    <Space direction="vertical" style={{ width: '100%' }} size="middle">
                        <Space align="center" size="middle">
                            {iconUrl ? (
                                <Avatar src={iconUrl} size={64} shape="square" />
                            ) : (
                                <Avatar icon={<PictureOutlined />} size={64} shape="square" style={{ backgroundColor: '#f0f0f0', color: '#999' }} />
                            )}
                            <Upload
                                accept="image/*"
                                showUploadList={false}
                                beforeUpload={(file) => {
                                    handleUpload(file as File);
                                    return false;
                                }}
                            >
                                <Button icon={<UploadOutlined />} loading={uploading}>
                                    上传头像
                                </Button>
                            </Upload>
                        </Space>
                        <Input
                            placeholder="或手动输入头像 URL: https://..."
                            value={iconUrl}
                            onChange={(e) => setIconUrl(e.target.value)}
                            allowClear
                        />
                    </Space>
                </ProForm.Item>
                <ProFormSelect
                    name="tts_voice"
                    label="TTS 音色"
                    options={[
                        { label: '火山通用女声 (BV001_streaming)', value: 'BV001_streaming' },
                        { label: '火山通用男声 (BV002_streaming)', value: 'BV002_streaming' },
                        // 可根据火山引擎支持的音色扩充
                    ]}
                    initialValue="BV001_streaming"
                    colProps={{ span: 12 }}
                />

                <ProFormTextArea
                    name="welcome_msg"
                    label="欢迎语"
                    placeholder="用户首次打开页面时 AI 的开场白"
                    colProps={{ span: 24 }}
                    fieldProps={{ autoSize: { minRows: 2, maxRows: 4 } }}
                />

                <ProFormTextArea
                    name="system_prompt"
                    label="System Prompt (人设与规则)"
                    rules={[{ required: true, message: '系统提示词不能为空' }]}
                    placeholder="# 角色\n你要设定的...\n# 规则..."
                    colProps={{ span: 24 }}
                    fieldProps={{
                        autoSize: { minRows: 10, maxRows: 25 },
                        style: { fontFamily: 'monospace' }
                    }}
                />

                <ProFormSlider
                    name="temperature"
                    label="温度 (创造性)"
                    min={0}
                    max={2}
                    step={0.1}
                    initialValue={0.3}
                    marks={{ 0: '严谨', 1: '平衡', 2: '放飞' }}
                    colProps={{ span: 12 }}
                />

                <ProFormDigit
                    name="max_tokens"
                    label="最大输出长度"
                    min={100}
                    max={32000}
                    initialValue={4096}
                    colProps={{ span: 12 }}
                />

                <ProFormSwitch
                    name="enable_tools"
                    label="启用 Function Calling (推荐工具)"
                    initialValue={true}
                    colProps={{ span: 8 }}
                />
                <ProFormSwitch
                    name="is_active"
                    label="是否激活"
                    initialValue={true}
                    colProps={{ span: 8 }}
                />
                <ProFormSwitch
                    name="is_default"
                    label="设为全局默认"
                    initialValue={false}
                    colProps={{ span: 8 }}
                    disabled={initialValues.is_default} // 已经是默认时，通过设其他为默认来修改
                />
            </ProForm>
        </Card>
    );
};

export default AiConfigEdit;
