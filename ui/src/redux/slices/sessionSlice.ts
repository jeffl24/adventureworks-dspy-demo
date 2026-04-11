import { createSlice, PayloadAction } from "@reduxjs/toolkit";
import { generateUUID } from "../../utils/uuidUtils";

interface SessionState {
  sessionID: string;
  newSession: boolean;
};

const initialState: SessionState = {
  sessionID: "",
  newSession: true,
};

const sessionSlice = createSlice({
  name: "session",
  initialState,
  reducers: {
    updateSessionID: (state, action: PayloadAction<string>) => {
      state.sessionID = action.payload;
      state.newSession = false;
    },
    generateNewSessionID: (state) => {
      state.sessionID = generateUUID();
      state.newSession = true;
    }
  }
});

export const { updateSessionID, generateNewSessionID } = sessionSlice.actions;
export default sessionSlice.reducer;