/**
 * 登录引导组件
 * 当游客对话轮次达到上限时，覆盖在输入框上方引导注册
 */

import { useNavigate } from 'react-router-dom';
import styles from './index.module.less';

interface Props {
    visible: boolean;
}

export default function LoginGate({ visible }: Props) {
    const navigate = useNavigate();

    if (!visible) return null;

    return (
        <div className={styles.container}>
            <div className={styles.content}>
                <span className={styles.icon}>🔒</span>
                <div className={styles.text}>
                    <p className={styles.title}>免费体验已达上限</p>
                    <p className={styles.desc}>注册后可解锁无限对话</p>
                </div>
                <button className={styles.btn} onClick={() => navigate('/auth')}>
                    立即注册
                </button>
            </div>
        </div>
    );
}
