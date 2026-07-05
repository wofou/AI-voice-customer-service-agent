import { useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useSelector, useDispatch } from 'react-redux';
import { Button, Toast, Input, NavBar } from 'antd-mobile';
import { RootState } from '@/store';
import { updateUser } from '@/store/authSlice';
import { request } from '@/api/request';
import styles from './index.module.less';

export default function ProfileEdit() {
    const navigate = useNavigate();
    const dispatch = useDispatch();
    const auth = useSelector((state: RootState) => state.auth);
    const { user } = auth;

    // 头像上传
    const fileInputRef = useRef<HTMLInputElement>(null);
    const [uploading, setUploading] = useState(false);

    // 昵称编辑
    const [nickname, setNickname] = useState(user?.nickname || '');
    const [savingNickname, setSavingNickname] = useState(false);

    // 密码修改相关状态
    const [oldPwd, setOldPwd] = useState('');
    const [newPwd, setNewPwd] = useState('');
    const [confirmPwd, setConfirmPwd] = useState('');
    const [submittingPwd, setSubmittingPwd] = useState(false);

    // ====== 头像上传 ======
    const handleAvatarClick = () => {
        fileInputRef.current?.click();
    };

    const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
        const file = e.target.files?.[0];
        if (!file) return;

        // 前端校验
        if (!file.type.startsWith('image/')) {
            Toast.show({ content: '请选择图片文件', position: 'bottom' });
            return;
        }
        if (file.size > 2 * 1024 * 1024) {
            Toast.show({ content: '图片不能超过 2MB', position: 'bottom' });
            return;
        }

        setUploading(true);
        try {
            const formData = new FormData();
            formData.append('file', file);

            const res: any = await fetch('/ark-h5/api/auth/avatar', {
                method: 'POST',
                headers: {
                    Authorization: `Bearer ${localStorage.getItem('auth_token')}`,
                },
                body: formData,
            }).then(r => r.json());

            if (res.success) {
                dispatch(updateUser({ avatar_url: res.data.avatar_url }));
                Toast.show({ content: '头像更新成功', icon: 'success', position: 'bottom' });
            } else {
                Toast.show({ content: res.error || '上传失败', position: 'bottom' });
            }
        } catch {
            Toast.show({ content: '网络异常，请稍后重试', position: 'bottom' });
        } finally {
            setUploading(false);
            // 重置 input，允许再次选择同一文件
            if (fileInputRef.current) fileInputRef.current.value = '';
        }
    };

    // ====== 昵称修改 ======
    const handleSaveNickname = async () => {
        const trimmed = nickname.trim();
        if (!trimmed) {
            Toast.show({ content: '昵称不能为空', position: 'bottom' });
            return;
        }
        if (trimmed.length > 20) {
            Toast.show({ content: '昵称不能超过20个字符', position: 'bottom' });
            return;
        }
        if (trimmed === user?.nickname) {
            return; // 未修改
        }

        setSavingNickname(true);
        try {
            const res: any = await request('/ark-h5/api/auth/profile', {
                method: 'PUT',
                body: { nickname: trimmed },
            });
            if (res.success) {
                dispatch(updateUser({ nickname: trimmed }));
                Toast.show({ content: '昵称已更新', icon: 'success', position: 'bottom' });
            } else {
                Toast.show({ content: res.error || '修改失败', position: 'bottom' });
            }
        } catch {
            Toast.show({ content: '网络异常，请稍后重试', position: 'bottom' });
        } finally {
            setSavingNickname(false);
        }
    };

    // ====== 密码修改 ======
    const handleChangePwd = async () => {
        if (!oldPwd.trim()) {
            Toast.show({ content: '请输入旧密码', position: 'bottom' });
            return;
        }
        if (!newPwd.trim() || newPwd.length < 6) {
            Toast.show({ content: '新密码至少6位', position: 'bottom' });
            return;
        }
        if (newPwd !== confirmPwd) {
            Toast.show({ content: '两次输入的新密码不一致', position: 'bottom' });
            return;
        }

        setSubmittingPwd(true);
        try {
            const res: any = await request('/ark-h5/api/auth/change-password', {
                method: 'POST',
                body: {
                    old_password: oldPwd,
                    new_password: newPwd,
                },
            });
            if (res.success) {
                Toast.show({ content: '密码修改成功', icon: 'success', position: 'bottom' });
                setOldPwd('');
                setNewPwd('');
                setConfirmPwd('');
            } else {
                Toast.show({ content: res.error || '修改失败', position: 'bottom' });
            }
        } catch {
            Toast.show({ content: '网络异常，请稍后重试', position: 'bottom' });
        } finally {
            setSubmittingPwd(false);
        }
    };

    return (
        <div className={styles.container}>
            <NavBar
                className={styles.navBar}
                back="返回"
                onBack={() => navigate(-1)}
            >
                编辑个人资料
            </NavBar>

            <div className={styles.content}>
                <div className={styles.section}>
                    <h3 className={styles.sectionTitle}>基本信息</h3>
                    <div className={styles.avatarRow} onClick={handleAvatarClick}>
                        <div className={styles.label}>头像</div>
                        <div className={styles.avatarWrapper}>
                            {user?.avatar_url ? (
                                <img
                                    src={user.avatar_url}
                                    alt="头像"
                                    className={styles.avatarImg}
                                />
                            ) : (
                                <div className={styles.avatarPlaceholder}>👤</div>
                            )}
                            <div className={styles.avatarOverlay}>
                                {uploading ? '⏳' : '📷'}
                            </div>
                        </div>
                        <input
                            ref={fileInputRef}
                            type="file"
                            accept="image/*"
                            style={{ display: 'none' }}
                            onChange={handleFileChange}
                        />
                    </div>
                    
                    <div className={styles.inputRow}>
                        <div className={styles.label}>昵称</div>
                        <Input
                            className={styles.input}
                            value={nickname}
                            onChange={(val) => setNickname(val)}
                            maxLength={20}
                            placeholder="输入新昵称"
                            clearable
                        />
                        <Button 
                            className={styles.saveBtn}
                            size="small"
                            color="primary"
                            fill="outline"
                            onClick={handleSaveNickname}
                            loading={savingNickname}
                            disabled={nickname === user?.nickname}
                        >
                            保存
                        </Button>
                    </div>
                </div>

                <div className={styles.section}>
                    <h3 className={styles.sectionTitle}>修改密码</h3>
                    <div className={styles.inputList}>
                        <div className={styles.inputRow}>
                            <div className={styles.label}>旧密码</div>
                            <Input
                                className={styles.input}
                                type="password"
                                placeholder="请输入当前密码"
                                value={oldPwd}
                                onChange={(val) => setOldPwd(val)}
                                clearable
                            />
                        </div>
                        <div className={styles.inputRow}>
                            <div className={styles.label}>新密码</div>
                            <Input
                                className={styles.input}
                                type="password"
                                placeholder="至少6位"
                                value={newPwd}
                                onChange={(val) => setNewPwd(val)}
                                clearable
                            />
                        </div>
                        <div className={styles.inputRow}>
                            <div className={styles.label}>确认密码</div>
                            <Input
                                className={styles.input}
                                type="password"
                                placeholder="再次输入新密码"
                                value={confirmPwd}
                                onChange={(val) => setConfirmPwd(val)}
                                clearable
                            />
                        </div>
                    </div>
                    
                    <Button
                        block
                        color="primary"
                        className={styles.submitBtn}
                        onClick={handleChangePwd}
                        loading={submittingPwd}
                        disabled={!oldPwd || !newPwd || !confirmPwd}
                    >
                        确认修改密码
                    </Button>
                </div>
            </div>
        </div>
    );
}
