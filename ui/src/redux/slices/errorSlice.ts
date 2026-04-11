import { createSlice, PayloadAction } from "@reduxjs/toolkit";

export interface ChatError {
  message: string;
  userMessage: string;
}

interface ErrorState {
  retryableError?: ChatError,
  fatalErrors: ChatError[],
  retriedErrors: ChatError[],
}

const initialState: ErrorState = {
  fatalErrors: [],
  retriedErrors: [],
}

export const errorSlice = createSlice({
  name: "error",
  initialState,
  reducers: {
    addFatalError: (state, action: PayloadAction<ChatError>) => {
      state.fatalErrors = [...state.fatalErrors, action.payload];
    },
    setRetryableError: (state, action: PayloadAction<ChatError>) => {
      state.retryableError = action.payload;
    },
    clearRetryableError: (state) => {
      if (state.retryableError) {
        state.retriedErrors = [...state.retriedErrors, state.retryableError];
        state.retryableError = undefined;
      }
    }
  }
});

export const { addFatalError, setRetryableError, clearRetryableError } = errorSlice.actions;
export default errorSlice.reducer;