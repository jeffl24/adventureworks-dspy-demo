import { createSlice, PayloadAction } from '@reduxjs/toolkit';
import { v4 as uuidv4 } from 'uuid';

export enum NotificationType {
  INFO,
  WARNING,
  ERROR,
};

export interface Notification {
  id: string;
  message: string;
  clearable: boolean;
  type: NotificationType
};

interface NotificationsState {
  notifications: Notification[];
};

const initialState: NotificationsState = {
  notifications: []
};

const notificationsSlice = createSlice({
  name: "notifications",
  initialState,
  reducers: {
    addNotification: (state, action: PayloadAction<Omit<Notification, 'id'>>) => {
      const { message, clearable, type } = action.payload;

      // Check for duplicates by message
      const notificationExists = state.notifications.some(
        (notification) => notification.message === message
      );

      if (!notificationExists) {
        // Add the new notification with a generated ID
        state.notifications.push({
          id: uuidv4(), // Generate a unique ID
          message,
          clearable,
          type,
        });
      };

      // Sort notifications by priority: ERROR -> WARNING -> INFO
      state.notifications.sort((a, b) => {
        const priorityOrder = [NotificationType.ERROR, NotificationType.WARNING, NotificationType.INFO];
        return priorityOrder.indexOf(a.type) - priorityOrder.indexOf(b.type);
      });
    },
    clearNotification: (state, action: PayloadAction<string>) => {
      state.notifications = state.notifications.filter(n => n.id != action.payload);
    },
    clearAllClearableNotifications: (state) => {
      state.notifications = state.notifications.filter(n => !n.clearable);
    }
  }
});

export const { addNotification, clearNotification, clearAllClearableNotifications } = notificationsSlice.actions;
export default notificationsSlice.reducer;