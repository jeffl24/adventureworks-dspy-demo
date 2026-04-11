import { Dispatch, Middleware } from "@reduxjs/toolkit";
import { RootState } from "../../store";
import { fetchTokenData } from "../thunks/tokenThunks";
import { updateTokenQuotaAndUsage } from "../slices/tokenSlice"
import { addFatalError } from "../slices/errorSlice";

const QUOTA_REACHED_MSG = "Your monthly token quota has been reached.";

// Middleware to listen for token changes and dispatch notifications
const tokenLimitMiddleware: Middleware<{}, RootState, Dispatch> =
  (storeAPI) => (next) => (action) => {
    // Capture the previous state before the action is processed
    const prevState = storeAPI.getState();

    // Pass the action to the next middleware/reducer
    const result = next(action);

    // Capture the new state after the action is processed
    const nextState = storeAPI.getState();

    // Check if this action updates the token metric(s)
    if (fetchTokenData.fulfilled.match(action) || updateTokenQuotaAndUsage.match(action)) {
      const wasQuotaReached = prevState.token.quotaReached;
      const isQuotaReached = nextState.token.quotaReached;

      // If quotaReached has changed to true, dispatch a notification
      if (!wasQuotaReached && isQuotaReached) {
        storeAPI.dispatch(
          addFatalError({
            message: QUOTA_REACHED_MSG,
            userMessage: QUOTA_REACHED_MSG,
          })
        )
      }
    }

    return result;
  };

export default tokenLimitMiddleware;
