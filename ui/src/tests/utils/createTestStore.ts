import { configureStore } from "@reduxjs/toolkit";
import { rootReducer, RootState } from "../../store";
import tokenLimitMiddleware from "../../redux/middleware/tokenLimitMiddleware";
import errorNotificationMiddleware from "../../redux/middleware/errorNotificationMiddleware";

export const createTestStore = (initialState?: Partial<RootState>) =>
  configureStore({
    reducer: rootReducer,
    middleware: (getDefaultMiddleware) =>
      getDefaultMiddleware()
        .concat(tokenLimitMiddleware)
        .concat(errorNotificationMiddleware),
    preloadedState: initialState,
  });