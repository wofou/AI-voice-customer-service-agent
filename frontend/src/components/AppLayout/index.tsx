/**
 * 带有底部 Tab 栏的全局布局
 */
import { Outlet } from 'react-router-dom';
import BottomTabBar from '@/components/BottomTabBar';
import styles from './index.module.less';

export default function AppLayout() {
    return (
        <div className={styles.appLayout}>
            <div className={styles.mainContent}>
                <Outlet />
            </div>
            <BottomTabBar />
        </div>
    );
}
