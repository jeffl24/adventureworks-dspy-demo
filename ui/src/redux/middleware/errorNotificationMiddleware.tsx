import { Dispatch, Middleware } from "@reduxjs/toolkit";
import { RootState } from "../../store";
import { addFatalError, setRetryableError } from "../slices/errorSlice";
import { addNotification, NotificationType } from "../slices/notificationsSlice";

const errorNotificationMiddleware: Middleware<{}, RootState, Dispatch> =
  (storeAPI) => (next) => (action) => {
    if (addFatalError.match(action)) {
      storeAPI.dispatch(
        addNotification({
          message: action.payload.message,
          clearable: false,
          type: NotificationType.ERROR,
        })
      );
    }

    if (setRetryableError.match(action)) {
      storeAPI.dispatch(
        addNotification({
          message: action.payload.message,
          clearable: true,
          type: NotificationType.WARNING,
        })
      );
    }
    return next(action);
  };

export default errorNotificationMiddleware;