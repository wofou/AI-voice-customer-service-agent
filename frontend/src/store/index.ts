import { configureStore } from '@reduxjs/toolkit';
import roomReducer from './roomSlice';
import deviceReducer from './deviceSlice';
import authReducer from './authSlice';

import preferenceReducer from './preferenceSlice';

export const store = configureStore({
  reducer: {
    room: roomReducer,
    device: deviceReducer,
    auth: authReducer,
    preference: preferenceReducer,
  },
  middleware: (getDefaultMiddleware) =>
    getDefaultMiddleware({
      serializableCheck: false,
    }),
});

export type RootState = ReturnType<typeof store.getState>;
export type AppDispatch = typeof store.dispatch;
