import { createSlice, PayloadAction } from "@reduxjs/toolkit";

interface LocalSettingsState {
  darkMode: boolean;
  verbose_output: boolean;
  autoScrollToBottom: boolean;
  requestConfig: Record<string, any>;
}

const initialState: LocalSettingsState = {
  darkMode: localStorage.getItem("darkMode") === "true",
  verbose_output: localStorage.getItem("verboseOutput") === "true",
  autoScrollToBottom: false,
  requestConfig: JSON.parse(localStorage.getItem("requestConfig") || "{}")
}

export const localSettingsSlice = createSlice({
  name: "localSettings",
  initialState,
  reducers: {
    setDarkMode: (state, action: PayloadAction<boolean>) => {
      state.darkMode = action.payload;
      localStorage.setItem("darkMode", action.payload.toString());
    },
    setVerboseOutput: (state, action: PayloadAction<boolean>) => {
      state.verbose_output = action.payload;
      localStorage.setItem("verboseOutput", action.payload.toString());
    },
    setAutoScrollToBottom: (state, action: PayloadAction<boolean>) => {
      state.autoScrollToBottom = action.payload;
    },
    setRequestConfig: (state, action: PayloadAction<Record<string, any>>) => {
      state.requestConfig = action.payload;
      localStorage.setItem("requestConfig", JSON.stringify(action.payload));
    },
    updateRequestConfig: (state, action: PayloadAction<{key: string, value: any}>) => {
      state.requestConfig[action.payload.key] = action.payload.value;
      localStorage.setItem("requestConfig", JSON.stringify(state.requestConfig));
    }
  },
});

export const { setDarkMode, setVerboseOutput, setAutoScrollToBottom, setRequestConfig, updateRequestConfig } = localSettingsSlice.actions;
export default localSettingsSlice.reducer;
