import { combineReducers, configureStore } from '@reduxjs/toolkit';
import tokenReducer from './redux/slices/tokenSlice';
import notificationsReducer from './redux/slices/notificationsSlice';
import sessionReducer from './redux/slices/sessionSlice';
import tokenLimitMiddleware from './redux/middleware/tokenLimitMiddleware';
import errorReducer from './redux/slices/errorSlice';
import errorNotificationMiddleware from './redux/middleware/errorNotificationMiddleware';
import localSettingsReducer from './redux/slices/localSettingsSlice';
import uiStateReducer from './redux/slices/uiStateSlice';

const reducers = {
  token: tokenReducer,
  notifications: notificationsReducer,
  session: sessionReducer,
  error: errorReducer,
  localSettings: localSettingsReducer,
  uiState: uiStateReducer,
};

const rootReducer = combineReducers(reducers);

export const store = configureStore({
  reducer: rootReducer,
  middleware: (getDefaultMiddleware) =>
    getDefaultMiddleware()
      .concat(tokenLimitMiddleware)
      .concat(errorNotificationMiddleware),
});

// Export rootReducer for testing purposes
export { rootReducer };

export type RootState = ReturnType<typeof rootReducer>;
export type AppDispatch = typeof store.dispatch;