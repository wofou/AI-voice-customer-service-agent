import { createSlice, createAsyncThunk, PayloadAction } from '@reduxjs/toolkit';
import { getPreferences, updatePreferences } from '@/api';

export interface PreferenceState {
  speedRatio: number;
  pitchRatio: number;
  volumeRatio: number;
  voiceType: string;
  showSubtitle: boolean;
  loading: boolean;
  error: string | null;
}

const initialState: PreferenceState = {
  speedRatio: 1.0,
  pitchRatio: 1.0,
  volumeRatio: 1.0,
  voiceType: '',
  showSubtitle: true,
  loading: false,
  error: null,
};

// 异步 Thunk：获取偏好
export const fetchPreferences = createAsyncThunk(
  'preference/fetchPreferences',
  async (_, { rejectWithValue }) => {
    try {
      const res = await getPreferences();
      if (res.success && res.data) {
        return res.data;
      }
      return rejectWithValue(res.error || '获取失败');
    } catch (err: any) {
      return rejectWithValue(err.message);
    }
  }
);

// 异步 Thunk：更新偏好
export const savePreferences = createAsyncThunk(
  'preference/savePreferences',
  async (
    data: {
      speedRatio?: number;
      pitchRatio?: number;
      volumeRatio?: number;
      voiceType?: string;
      showSubtitle?: boolean;
    },
    { rejectWithValue }
  ) => {
    try {
      // 转换驼峰到下划线
      const payload: any = {};
      if (data.speedRatio !== undefined) payload.speed_ratio = data.speedRatio;
      if (data.pitchRatio !== undefined) payload.pitch_ratio = data.pitchRatio;
      if (data.volumeRatio !== undefined) payload.volume_ratio = data.volumeRatio;
      if (data.voiceType !== undefined) payload.voice_type = data.voiceType;
      if (data.showSubtitle !== undefined) payload.show_subtitle = data.showSubtitle;

      const res = await updatePreferences(payload);
      if (res.success && res.data) {
        return res.data;
      }
      return rejectWithValue(res.error || '保存失败');
    } catch (err: any) {
      return rejectWithValue(err.message);
    }
  }
);

export const preferenceSlice = createSlice({
  name: 'preference',
  initialState,
  reducers: {
    // 纯本地更新（用于未登录访客或即时 UI 反馈）
    setLocalPreference(
      state,
      action: PayloadAction<Partial<PreferenceState>>
    ) {
      Object.assign(state, action.payload);
    },
    resetPreferences() {
      return initialState;
    },
  },
  extraReducers: (builder) => {
    builder
      // fetchPreferences
      .addCase(fetchPreferences.pending, (state) => {
        state.loading = true;
        state.error = null;
      })
      .addCase(fetchPreferences.fulfilled, (state, action) => {
        state.loading = false;
        state.speedRatio = action.payload.speed_ratio;
        state.pitchRatio = action.payload.pitch_ratio;
        state.volumeRatio = action.payload.volume_ratio;
        state.voiceType = action.payload.voice_type;
        state.showSubtitle = action.payload.show_subtitle;
      })
      .addCase(fetchPreferences.rejected, (state, action) => {
        state.loading = false;
        state.error = action.payload as string;
      })
      // savePreferences
      .addCase(savePreferences.fulfilled, (state, action) => {
        state.speedRatio = action.payload.speed_ratio;
        state.pitchRatio = action.payload.pitch_ratio;
        state.volumeRatio = action.payload.volume_ratio;
        state.voiceType = action.payload.voice_type;
        state.showSubtitle = action.payload.show_subtitle;
      });
  },
});

export const { setLocalPreference, resetPreferences } = preferenceSlice.actions;

export default preferenceSlice.reducer;
