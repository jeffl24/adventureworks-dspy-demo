import { createSlice, PayloadAction } from '@reduxjs/toolkit';
import { fetchTokenData } from '../thunks/tokenThunks';

interface TokenUsageData {
  month: number;
  token_quota: number;
  usage: number;
  username: string;
  year: number;
}

interface TokenState extends TokenUsageData {
  quotaReached: boolean;
}

const initialState: TokenState = {
  month: 0,
  token_quota: 0,
  usage: 0,
  username: "",
  year: 0,
  quotaReached: false,
};

export const tokenSlice = createSlice({
  name: 'token',
  initialState,
  reducers: {
    updateTokenQuotaAndUsage: (state, action: PayloadAction<{token_quota: number, usage: number}>) => {
      if (action.payload != null) {
        state.token_quota = action.payload.token_quota;
        state.usage = action.payload.usage;
        state.quotaReached =
          action.payload.token_quota == -1
            ? false
            : action.payload.usage > action.payload.token_quota;
      }
    },
  },
  extraReducers: (builder) => {
    builder
      .addCase(fetchTokenData.fulfilled, (state, action) => {
        const { month, token_quota, usage, username, year } = action.payload as TokenUsageData;

        state.month = month;
        state.token_quota = token_quota;
        state.usage = usage;
        state.username = username;
        state.year = year;

        state.quotaReached = token_quota == -1 ? false : usage > token_quota;
      })
  }
});

export const { updateTokenQuotaAndUsage } = tokenSlice.actions;

export default tokenSlice.reducer;