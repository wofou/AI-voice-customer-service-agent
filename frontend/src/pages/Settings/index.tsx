import React, { useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { NavBar, Slider, Switch, Selector, Toast, Button } from 'antd-mobile';
import { useSelector, useDispatch } from 'react-redux';
import type { RootState, AppDispatch } from '@/store';
import {
  setLocalPreference,
  savePreferences,
  fetchPreferences,
} from '@/store/preferenceSlice';
import { useTranslation } from 'react-i18next';
import styles from './index.module.less';

const Settings: React.FC = () => {
  const navigate = useNavigate();
  const dispatch = useDispatch<AppDispatch>();
  const { t, i18n } = useTranslation();

  const {
    speedRatio,
    pitchRatio,
    volumeRatio,
    voiceType,
    showSubtitle,
  } = useSelector((state: RootState) => state.preference);
  const { token } = useSelector((state: RootState) => state.auth);
  const isLogin = !!token;

  // 初次进入时拉取一次最新配置（如果已登录）
  useEffect(() => {
    if (isLogin) {
      dispatch(fetchPreferences());
    }
  }, [isLogin, dispatch]);

  const handleBack = () => {
    navigate(-1);
  };

  const handleSliderChange = (field: 'speedRatio' | 'pitchRatio' | 'volumeRatio') => async (val: number | number[]) => {
    const value = Array.isArray(val) ? val[0] : val;
    // 先本地更新 UI
    dispatch(setLocalPreference({ [field]: value }));
    // 触发后端保存
    if (isLogin) {
      try {
        await dispatch(savePreferences({ [field]: value })).unwrap();
        Toast.show({ content: t('profile.saved', '已保存'), position: 'bottom' });
      } catch (e: any) {
        Toast.show({ content: e || t('profile.saveFail', '保存失败'), icon: 'fail' });
      }
    }
  };

  const handleSwitchChange = async (checked: boolean) => {
    dispatch(setLocalPreference({ showSubtitle: checked }));
    if (isLogin) {
      try {
        await dispatch(savePreferences({ showSubtitle: checked })).unwrap();
        Toast.show({ content: t('profile.saved', '已保存'), position: 'bottom' });
      } catch (e: any) {
        Toast.show({ content: e || t('profile.saveFail', '保存失败'), icon: 'fail' });
      }
    }
  };

  const options = [
    { label: t('profile.voiceDefault', '默认音色'), value: '' },
    { label: t('profile.voiceCancan', '灿灿 (活泼女声)'), value: 'BV001_streaming' },
    { label: t('profile.voiceZixin', '梓辛 (沉稳男声)'), value: 'BV002_streaming' },
  ];

  const handleVoiceChange = async (arr: string[]) => {
    const val = arr[0] || '';
    dispatch(setLocalPreference({ voiceType: val }));
    if (isLogin) {
      try {
        await dispatch(savePreferences({ voiceType: val })).unwrap();
        Toast.show({ content: t('profile.saved', '已保存'), position: 'bottom' });
      } catch (e: any) {
        Toast.show({ content: e || t('profile.saveFail', '保存失败'), icon: 'fail' });
      }
    }
  };

  const handleLangChange = (arr: string[]) => {
    const lng = arr[0] || 'zh';
    i18n.changeLanguage(lng);
    Toast.show({ content: t('common.confirm'), position: 'bottom' });
  };

  return (
    <div className={styles.container}>
      <NavBar onBack={handleBack} className={styles.navbar}>
        {t('profile.settingsTitle')}
      </NavBar>

      <div className={styles.content}>
        <div className={styles.section}>
          <div className={styles.sectionHeader}>{t('profile.language', '语言设置')}</div>
          
          <div className={styles.controlItem}>
            <div className={styles.controlHeader}>
              <span className={styles.controlTitle}>{t('profile.languageSub', '界面语言')}</span>
            </div>
            <Selector
              columns={2}
              options={[
                { label: '简体中文', value: 'zh' },
                { label: 'English', value: 'en' }
              ]}
              value={[i18n.language?.startsWith('en') ? 'en' : 'zh']}
              onChange={handleLangChange}
              className={styles.selector}
            />
          </div>
        </div>

        <div className={styles.section}>
          <div className={styles.sectionHeader}>{t('profile.callAndDisplay', '通话与展示')}</div>

          <div className={styles.listItem}>
            <div className={styles.itemInfo}>
              <div className={styles.itemTitle}>{t('profile.showSubtitle', '实时字幕')}</div>
              <div className={styles.itemDesc}>{t('profile.subtitleDesc', '在对话过程中显示文字字幕')}</div>
            </div>
            <Switch
              checked={showSubtitle}
              onChange={handleSwitchChange}
              style={{
                '--checked-color': '#4361ee',
              }}
            />
          </div>
        </div>

        <div className={styles.section}>
          <div className={styles.sectionHeader}>{t('profile.aiVoiceSettings', 'AI 声音设置')}</div>

          <div className={styles.controlItem}>
            <div className={styles.controlHeader}>
              <span className={styles.controlTitle}>{t('profile.speedAdjust', '语速调节')}</span>
              <span className={styles.controlValue}>{speedRatio.toFixed(1)}x</span>
            </div>
            <Slider
              min={0.5}
              max={2.0}
              step={0.1}
              value={speedRatio}
              onChange={handleSliderChange('speedRatio')}
              style={{ '--fill-color': '#4361ee' }}
            />
          </div>

          <div className={styles.controlItem}>
            <div className={styles.controlHeader}>
              <span className={styles.controlTitle}>{t('profile.volumeAdjust', '音量调节')}</span>
              <span className={styles.controlValue}>{Math.round(volumeRatio * 100)}%</span>
            </div>
            <Slider
              min={0.5}
              max={2.0}
              step={0.1}
              value={volumeRatio}
              onChange={handleSliderChange('volumeRatio')}
              style={{ '--fill-color': '#4361ee' }}
            />
          </div>

          <div className={styles.controlItem}>
            <div className={styles.controlHeader}>
              <span className={styles.controlTitle}>{t('profile.pitchAdjust', '音调调节')}</span>
              <span className={styles.controlValue}>{pitchRatio.toFixed(1)}x</span>
            </div>
            <Slider
              min={0.5}
              max={2.0}
              step={0.1}
              value={pitchRatio}
              onChange={handleSliderChange('pitchRatio')}
              style={{ '--fill-color': '#4361ee' }}
            />
          </div>

          <div className={styles.controlItem}>
            <div className={styles.controlHeader}>
              <span className={styles.controlTitle}>{t('profile.voiceOverride', '专属音色覆盖')}</span>
            </div>
            <Selector
              columns={3}
              options={options}
              value={[voiceType]}
              onChange={handleVoiceChange}
              className={styles.selector}
            />
            <div className={styles.itemDesc} style={{ marginTop: '12px' }}>
              {t('profile.voiceOverrideDesc', '若选择具体音色，将覆盖 AI 原有设定的声音。')}
            </div>
          </div>
        </div>

        {!isLogin && (
          <div className={styles.guestHint}>
            {t('profile.guestHintSettings', '提示：您当前未登录，偏好设置仅在本地生效。登录后可跨设备同步。')}
          </div>
        )}
      </div>
    </div>
  );
};

export default Settings;
