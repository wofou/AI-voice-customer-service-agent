import React, { useEffect, useState } from 'react';
import { NavBar, Button, Toast, List, Space, Dialog, Skeleton, InfiniteScroll } from 'antd-mobile';
import { useNavigate } from 'react-router-dom';
import Api from '@/api';
import styles from './index.module.less';

interface AccountStatus {
  balance: number;
  checked_today: boolean;
  streak_days: number;
  exchange_rate: number;
}

interface Transaction {
  id: number;
  amount: number;
  type: string;
  memo: string;
  created_at: string;
}

const Checkin: React.FC = () => {
  const navigate = useNavigate();
  const [loading, setLoading] = useState(true);
  const [account, setAccount] = useState<AccountStatus>({
    balance: 0,
    checked_today: false,
    streak_days: 0,
    exchange_rate: 50,
  });

  const [transactions, setTransactions] = useState<Transaction[]>([]);
  const [hasMore, setHasMore] = useState(true);
  const [page, setPage] = useState(1);
  const [checkinLoading, setCheckinLoading] = useState(false);

  useEffect(() => {
    fetchAccountData();
  }, []);

  const fetchAccountData = async () => {
    try {
      const res: any = await Api.getPointsAccount();
      if (res?.success) {
        setAccount(res.data);
      } else {
        Toast.show({ icon: 'fail', content: res?.error || '加载账号信息失败' });
      }
    } catch (err) {
      console.error(err);
      Toast.show({ icon: 'fail', content: '网络错误' });
    } finally {
      setLoading(false);
    }
  };

  const loadMoreTransactions = async () => {
    try {
      const res: any = await Api.getPointsTransactions(page, 20);
      if (res?.success) {
        setTransactions(prev => [...prev, ...res.data.items]);
        setHasMore(transactions.length + res.data.items.length < res.data.total);
        setPage(p => p + 1);
      } else {
        setHasMore(false);
      }
    } catch (error) {
      console.error('加载流水失败:', error);
      setHasMore(false);
    }
  };

  const handleCheckin = async () => {
    if (account.checked_today) return;
    setCheckinLoading(true);
    try {
      const res: any = await Api.checkin();
      if (res?.success) {
        Toast.show({
          icon: 'success',
          content: `签到成功，+${res.points_awarded} 积分`,
        });
        setAccount(prev => ({
          ...prev,
          checked_today: true,
          balance: res.balance,
          streak_days: res.streak_days,
        }));
        // 刷新流水条目（简单起见，重置列表页）
        setPage(1);
        setTransactions([]);
        setHasMore(true);
      } else {
        Toast.show({ icon: 'fail', content: res?.error || '签到失败' });
      }
    } catch (err) {
      console.error(err);
      Toast.show({ icon: 'fail', content: '服务异常' });
    } finally {
      setCheckinLoading(false);
    }
  };

  const handleExchange = () => {
    if (account.balance < account.exchange_rate) {
      Dialog.alert({
        content: `积分不足，单次兑换需要 ${account.exchange_rate} 积分。目前余额：${account.balance}`,
        confirmText: '我知道了',
      });
      return;
    }

    Dialog.confirm({
      title: '积分兑换',
      content: `确认使用 ${account.exchange_rate} 积分兑换 1 次额外对话额度吗？`,
      confirmText: '确认兑换',
      cancelText: '取消',
      onConfirm: async () => {
        try {
          const res: any = await Api.exchangePoints(1);
          if (res?.success) {
            Toast.show({
              icon: 'success',
              content: '兑换成功！',
            });
            setAccount(prev => ({
              ...prev,
              balance: res.remaining_balance,
            }));
            // 刷新流水部分
            setPage(1);
            setTransactions([]);
            setHasMore(true);
          } else {
            Toast.show({ icon: 'fail', content: res?.error || '兑换失败' });
          }
        } catch (error) {
          console.error(error);
          Toast.show({ icon: 'fail', content: '服务器异常' });
        }
      },
    });
  };

  const formatDate = (dateStr: string) => {
    if (!dateStr) return '';
    const date = new Date(dateStr);
    return `${date.getMonth() + 1}/${date.getDate()} ${String(date.getHours()).padStart(2, '0')}:${String(date.getMinutes()).padStart(2, '0')}`;
  };

  return (
    <div className={styles.container}>
      <NavBar onBack={() => navigate(-1)} className={styles.navBar}>
        每日签到
      </NavBar>

      {loading ? (
        <div style={{ padding: 20 }}>
          <Skeleton.Title animated />
          <Skeleton.Paragraph lineCount={3} animated />
        </div>
      ) : (
        <div className={styles.content}>
          <div className={styles.headerCard}>
            <div className={styles.scoreRow}>
              <div className={styles.scoreBox}>
                <span className={styles.scoreTitle}>我的积分</span>
                <span className={styles.scoreValue}>{account.balance}</span>
              </div>
              <div className={styles.streakBox}>
                <span className={styles.streakTitle}>已连续签到</span>
                <span className={styles.streakValue}>{account.streak_days} <span style={{ fontSize: 12 }}>天</span></span>
              </div>
            </div>

            <Button
              className={`${styles.checkinBtn} ${account.checked_today ? styles.disabledBtn : ''}`}
              shape="rounded"
              color="primary"
              size="large"
              loading={checkinLoading}
              onClick={handleCheckin}
            >
              {account.checked_today ? '今日已签到' : '立即签到'}
            </Button>

            <div className={styles.exchangeBox}>
              <span>{account.exchange_rate} 积分 = 1 次额外对话</span>
              <Button
                size="small"
                fill="outline"
                color="primary"
                onClick={handleExchange}
                className={styles.exchangeBtn}
              >
                兑换
              </Button>
            </div>
          </div>

          <div className={styles.listSection}>
            <div className={styles.listTitle}>积分明细</div>
            <List className={styles.txList}>
              {transactions.map((tx) => (
                <List.Item
                  key={tx.id}
                  title={tx.memo || (tx.type === 'checkin' ? '签到奖励' : '兑换消费')}
                  description={formatDate(tx.created_at)}
                  extra={<span className={tx.amount > 0 ? styles.positiveText : styles.negativeText}>
                    {tx.amount > 0 ? `+${tx.amount}` : tx.amount}
                  </span>}
                />
              ))}
            </List>
            <InfiniteScroll loadMore={loadMoreTransactions} hasMore={hasMore}>
              {hasMore ? <span>加载中...</span> : <span className={styles.noMore}>没有更多了</span>}
            </InfiniteScroll>
          </div>
        </div>
      )}
    </div>
  );
};

export default Checkin;
