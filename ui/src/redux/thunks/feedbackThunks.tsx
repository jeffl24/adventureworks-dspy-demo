import { createAsyncThunk } from "@reduxjs/toolkit";
import { getAuthorizedHeaders } from "../../utils/authUtils";
import { fetchData } from "../../services/apiService";
import { API_FEEDBACK } from "../../constants";
import { handleThunkError } from "../../utils/errorHandler";
import { addNotification, NotificationType } from "../slices/notificationsSlice";

export interface MessageFeedbackRequestPayload {
  session_id: string;
  message_index: number;
  username?: string;
  state: string;
  score: number;
  comment: string;
  question: string;
  answer: string;
  chat_history: any[];
  context: any[];
}

export const postMessageFeedback = createAsyncThunk(
  "user/postMessageFeedback",
  async(payload: MessageFeedbackRequestPayload, { dispatch, rejectWithValue }) => {
    try {
      // Get the authorized headers with JWT
      const headers = await getAuthorizedHeaders();
      
      // Call the user token data API with the headers
      const result = await fetchData(API_FEEDBACK, {
        method: 'POST',
        headers,
        body: payload
      });

      return result;
    } catch (error) {
      let errorPayload = handleThunkError(error);
      
      // Add a warning notification for user
      dispatch(
        addNotification({
          message: `Error occurred during feedback submission: ${errorPayload.message}`,
          clearable: true,
          type: NotificationType.WARNING,
        })
      );

      return rejectWithValue(errorPayload);
    }
  }
)