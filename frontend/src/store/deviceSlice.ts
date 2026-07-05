import { createSlice, PayloadAction } from '@reduxjs/toolkit';

export interface DeviceState {
  audioInputs: MediaDeviceInfo[];
  audioOutputs: MediaDeviceInfo[];
  selectedMicrophone?: string;
  devicePermissions: {
    audio: boolean;
    video: boolean;
  };
}

const initialState: DeviceState = {
  audioInputs: [],
  audioOutputs: [],
  selectedMicrophone: undefined,
  devicePermissions: {
    audio: false,
    video: false,
  },
};

export const deviceSlice = createSlice({
  name: 'device',
  initialState,
  reducers: {
    updateMediaInputs(
      state,
      action: PayloadAction<{
        audioInputs?: MediaDeviceInfo[];
        audioOutputs?: MediaDeviceInfo[];
      }>
    ) {
      if (action.payload.audioInputs) {
        state.audioInputs = action.payload.audioInputs;
      }
      if (action.payload.audioOutputs) {
        state.audioOutputs = action.payload.audioOutputs;
      }
    },
    updateSelectedDevice(state, action: PayloadAction<{ selectedMicrophone?: string }>) {
      if (action.payload.selectedMicrophone !== undefined) {
        state.selectedMicrophone = action.payload.selectedMicrophone;
      }
    },
    setDevicePermissions(state, action: PayloadAction<{ audio: boolean; video: boolean }>) {
      state.devicePermissions = action.payload;
    },
  },
});

export const { updateMediaInputs, updateSelectedDevice, setDevicePermissions } =
  deviceSlice.actions;

export default deviceSlice.reducer;
