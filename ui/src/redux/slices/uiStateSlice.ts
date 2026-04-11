import { createSlice, PayloadAction } from "@reduxjs/toolkit";

interface UIState {
  userHasLoadedSessions: boolean;
  userHasActiveChat: boolean;
}

const initialState: UIState = {
  userHasLoadedSessions: false,
  userHasActiveChat: false,
}

const uiStateSlice = createSlice({
  name: "uiState",
  initialState,
  reducers: {
     // Reducer to update whether the user has loaded sessions
     setUserHasLoadedSessions(state, action: PayloadAction<boolean>) {
      state.userHasLoadedSessions = action.payload;
    },
    // Reducer to update whether the user has an active chat (chat used tokens and/or includes history)
    setUserHasActiveChat(state, action: PayloadAction<boolean>) {
      state.userHasActiveChat = action.payload;
    },
  }
});

export const { setUserHasLoadedSessions, setUserHasActiveChat } = uiStateSlice.actions;
export default uiStateSlice.reducer;