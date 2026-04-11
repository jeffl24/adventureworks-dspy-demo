import { createAsyncThunk } from '@reduxjs/toolkit';
import { fetchData } from '../../services/apiService';
import { getAuthorizedHeaders } from '../../utils/authUtils';
import { API_TOKEN } from '../../constants';
import { handleThunkError } from '../../utils/errorHandler';
import { addFatalError } from '../slices/errorSlice';

export const fetchTokenData = createAsyncThunk(
  "user/fetchTokenData",
  async (_, { dispatch, rejectWithValue }) => {
    try {
      // Get the authorized headers with JWT
      const headers = await getAuthorizedHeaders();
      
      // Call the user token data API with the headers
      const result = await fetchData(API_TOKEN, {
        method: 'GET',
        headers,
      });

      return result;
    } catch (error) {
      let errorPayload = handleThunkError(error);
      let message = `A token request error occurred: ${errorPayload.message || "Unknown error"}`

      // Set fatal error
      dispatch(
        addFatalError({
          message,
          userMessage: message
        })
      );

      return rejectWithValue(errorPayload);
    }
  }
);