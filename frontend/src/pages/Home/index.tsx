/**
 * 首页 - 场景选择 & 启动对话
 */

import { useEffect, useState, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { useDispatch, useSelector } from 'react-redux';
import { Button, Toast, SpinLoading } from 'antd-mobile';
import type { RootState } from '@/store';
import { updateScene, updateSceneConfig, updateRTCConfig } from '@/store/roomSlice';
import Apis from '@/api';
import type { SceneConfig, RTCConfig } from '@/types';
import styles from './index.module.less';

export default function Home() {
  const navigate = useNavigate();
  const dispatch = useDispatch();
  const { scene, sceneConfigMap } = useSelector((state: RootState) => state.room);
  const [loading, setLoading] = useState(true);

  /** 拉取场景数据 */
  useEffect(() => {
    const fetchScenes = async () => {
      try {
        const { scenes } = await Apis.getScenes();
        if (!scenes?.length) {
          Toast.show({ content: '未获取到场景配置', icon: 'fail' });
          return;
        }

        dispatch(updateScene(scenes[0].scene.id));
        dispatch(
          updateSceneConfig(
            scenes.reduce<Record<string, SceneConfig>>((map, item) => {
              map[item.scene.id] = item.scene;
              return map;
            }, {})
          )
        );
        dispatch(
          updateRTCConfig(
            scenes.reduce<Record<string, RTCConfig>>((map, item) => {
              map[item.scene.id] = item.rtc;
              return map;
            }, {})
          )
        );
      } catch (err) {
        Toast.show({ content: '获取配置失败，请检查后端服务', icon: 'fail' });
        console.error(err);
      } finally {
        setLoading(false);
      }
    };

    fetchScenes();
  }, [dispatch]);

  const currentScene = sceneConfigMap[scene];

  /** 进入对话页面（解锁 AudioContext 以确保 AI 音频可播放） */
  const handleStart = useCallback(() => {
    if (!scene) {
      Toast.show({ content: '请先选择场景' });
      return;
    }

    // 在用户点击上下文中解锁 AudioContext
    // 解决浏览器 autoplay policy：后续 RTC 远端音频才能正常播放
    try {
      const ctx = new AudioContext();
      ctx.resume().then(() => ctx.close()).catch(() => { });
    } catch { }

    navigate('/chat');
  }, [scene, navigate]);

  if (loading) {
    return (
      <div className={styles.loadingPage}>
        <SpinLoading color="white" style={{ '--size': '48px' }} />
        <p>加载中...</p>
      </div>
    );
  }

  return (
    <div className={styles.container}>
      {/* 顶部 */}
      <div className={styles.header}>
        <h1 className={styles.title}>AI助手</h1>
        <p className={styles.subtitle}>实时 AI 对话体验</p>
      </div>

      {/* 场景卡片 */}
      <div className={styles.sceneArea}>
        {Object.values(sceneConfigMap).map((s) => (
          <div
            key={s.id}
            className={`${styles.sceneCard} ${scene === s.id ? styles.active : ''}`}
            onClick={() => dispatch(updateScene(s.id))}
          >
            <div className={styles.sceneIcon}>
              {s.icon ? (
                <img src={s.icon} alt={s.name} />
              ) : (
                <div className={styles.iconPlaceholder}>🤖</div>
              )}
            </div>
            <div className={styles.sceneInfo}>
              <div className={styles.sceneName}>{s.name || s.id}</div>
              <div className={styles.sceneTags}>
                {s.isInterruptMode && <span className={styles.tag}>可打断</span>}
                {s.isVision && <span className={styles.tag}>视觉</span>}
              </div>
            </div>
          </div>
        ))}
      </div>

      {/* 底部按钮 */}
      <div className={styles.footer}>
        <Button
          block
          color="primary"
          size="large"
          shape="rounded"
          className={styles.startBtn}
          onClick={handleStart}
          disabled={!scene}
        >
          开始对话
        </Button>
        <p className={styles.tip}>
          {currentScene?.name
            ? `当前场景：${currentScene.name}`
            : '请选择一个 AI 场景'}
        </p>
      </div>
    </div>
  );
}
