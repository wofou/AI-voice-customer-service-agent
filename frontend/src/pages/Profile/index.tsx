import { useNavigate } from 'react-router-dom';
import { useSelector, useDispatch } from 'react-redux';
import { Button } from 'antd-mobile';
import { RootState } from '@/store';
import { clearAuth } from '@/store/authSlice';
import { useTranslation } from 'react-i18next';
import styles from './index.module.less';

export default function Profile() {
    const navigate = useNavigate();
    const dispatch = useDispatch();
    const { t } = useTranslation();
    const auth = useSelector((state: RootState) => state.auth);
    const { token, user, chatRounds, maxFreeRounds } = auth;

    const handleLogout = () => {
        dispatch(clearAuth());
        window.location.href = '/ark-h5/';
    };

    const handleEditProfile = () => {
        navigate('/profile/edit');
    };

    return (
        <div className={styles.container}>
            <div className={styles.header}>
                <h1 className={styles.title}>{t('nav.profile')}</h1>
            </div>

            {token && user ? (
                <div className={styles.profileCard}>
                    {/* 用户头像和信息区域，点击跳转到编辑页 */}
                    <div className={styles.userInfoRow} onClick={handleEditProfile}>
                        <div className={styles.avatarWrapper}>
                            {user.avatar_url ? (
                                <img
                                    src={user.avatar_url}
                                    alt="头像"
                                    className={styles.avatarImg}
                                />
                            ) : (
                                <div className={styles.avatar}>👤</div>
                            )}
                        </div>
                        <div className={styles.userInfo}>
                            <h2 className={styles.nicknameDisplay}>{user.nickname}</h2>
                            <p>{user.phone}</p>
                        </div>
                        <div className={styles.editArrow}>›</div>
                    </div>

                    <div className={styles.rights}>
                        <div className={styles.tag}>
                            <span>{t('profile.rights')}</span>
                            <span className={styles.check}>✓</span>
                        </div>
                    </div>

                    <div className={styles.menuList}>
                        <div className={styles.menuItem} onClick={() => navigate('/profile/checkin')}>
                            <span className={styles.menuIcon}>🎯</span>
                            <span className={styles.menuLabel}>{t('profile.checkin', '积分签到')}</span>
                            <span className={styles.menuArrow}>›</span>
                        </div>
                        <div className={styles.menuItem} onClick={() => navigate('/profile/messages')}>
                            <span className={styles.menuIcon}>💬</span>
                            <span className={styles.menuLabel}>{t('messages.title')}</span>
                            <span className={styles.menuArrow}>›</span>
                        </div>
                        <div className={styles.menuItem} onClick={() => navigate('/profile/settings')}>
                            <span className={styles.menuIcon}>⚙️</span>
                            <span className={styles.menuLabel}>{t('profile.settingsTitle')}</span>
                            <span className={styles.menuArrow}>›</span>
                        </div>
                    </div>

                    <Button block color="danger" fill="outline" className={styles.logoutBtn} onClick={handleLogout}>
                        {t('profile.logout')}
                    </Button>
                </div>
            ) : (
                <div className={styles.loginGuide}>
                    <div className={styles.loginIcon}>👻</div>
                    <h2 className={styles.loginTitle}>{t('profile.guestTitle', '游客身份')}</h2>
                    <p className={styles.loginDesc}>
                        {t('profile.freeChats', { remaining: Math.max(0, maxFreeRounds - chatRounds), total: maxFreeRounds })}
                    </p>
                    <Button className={styles.loginBtn} onClick={() => navigate('/auth')}>
                        {t('profile.login')}
                    </Button>
                </div>
            )}
        </div>
    );
}
