import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { getAuthorizedHeaders } from "../utils/authUtils";
import { useDispatch, useSelector } from "react-redux";
import { AppDispatch, RootState } from "../store";
import { deleteData, fetchData } from "../services/apiService";
import { API_USER_SESSIONS } from "../constants";
import { addNotification, NotificationType } from "../redux/slices/notificationsSlice";
import { setUserHasLoadedSessions } from "../redux/slices/uiStateSlice";
import { useEmitter } from "./useEmitter";
import { generateUUID } from "../utils/uuidUtils";

export interface UserSession {
  session_id: string;
  last_date_updated: string;
  summary_title: string;
}

interface UserSessionsResponse {
  user_sessions: UserSession[];
}


const useSidebar = () => {
  const [chatMap, setChatMap] = useState<Map<string, UserSession[]>>(new Map());
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const { sessionID: reduxSessionID } = useSelector(
    (state: RootState) => state.session
  );
  const dispatch: AppDispatch = useDispatch();
  const emitter = useEmitter();
  const navigate = useNavigate();

  const updateSidebar = async () => {
    const headers = await getAuthorizedHeaders();
    let data: UserSessionsResponse | null = null;

    try {
      data = await fetchData(API_USER_SESSIONS, {
        headers,
      });
    } catch (error) {
      const errMsg =
        error instanceof Error
          ? `Error loading previous session(s): ${error.message}.`
          : "An unknown error occurred loading previous session(s).";

      dispatch(
        addNotification({
          message: errMsg,
          clearable: true,
          type: NotificationType.WARNING,
        })
      );
      return;
    }

    if (!data || !data.user_sessions) return;

    const sortedUserSessions = sortUserSessions(data.user_sessions);

    setChatMap(sortedUserSessions);
    dispatch(setUserHasLoadedSessions(sortedUserSessions.size > 0))
  }

  const handleNewSession = async () => {
    // Generate a new session ID and navigate to it
    const newSessionId = generateUUID();
    navigate(`/chat/${newSessionId}`);
    
    // Reload the sidebar to refresh the session list
    await updateSidebar();
  }

  // Register emitter events
  useEffect(() => {
    emitter.on("all_sessions_deleted", handleNewSession);
    return () => emitter.off("all_sessions_deleted", handleNewSession);
  }, [emitter, updateSidebar]);

  // Sorts user sessions by their last updated date in descending order and groups them by month and year.
  const sortUserSessions = (
    user_sessions: UserSession[]
  ): Map<string, UserSession[]> => {
    return user_sessions
      .sort(
        (a, b) =>
          new Date(b.last_date_updated).getTime() -
          new Date(a.last_date_updated).getTime()
      )
      .reduce((map, session) => {
        const month = new Date(session.last_date_updated).toLocaleString(
          "default",
          {
            month: "long",
            year: "numeric",
          }
        );

        if (!map.has(month)) {
          map.set(month, []);
        }
        map.get(month)?.push(session);

        return map;
      }, new Map<string, UserSession[]>());
  };


  const handleLoadSession = async (sessionID: string) => {
    // Navigate to the specific session URL
    // The ChatContainer will handle loading the session data
    navigate(`/chat/${sessionID}`);
  }

  const handleSidebarToggle = () => {
    setSidebarOpen((prev) => !prev);
  }

  const handleDeleteSession = async (sessionID: string) => {
    const headers = await getAuthorizedHeaders();

    try {
      await deleteData(`${API_USER_SESSIONS}/${sessionID}`, {
        headers
      });
    } catch (error) {
      const errMsg =
        error instanceof Error
          ? `Error deleting session ${sessionID}: ${error.message}`
          : `An unknown error occurred deleting session ${sessionID}.`;

      dispatch(
        addNotification({
          message: errMsg,
          clearable: true,
          type: NotificationType.WARNING,
        })
      );
      return;
    }

    // If deleted session is current viewable session, create a new session
    if (reduxSessionID === sessionID) {
      await handleNewSession();
      return;
    }

    // Reload the sidebar
    await updateSidebar();
  }

  return {
    sidebarOpen,
    chatMap,
    updateSidebar,
    handleLoadSession,
    handleSidebarToggle,
    handleNewSession,
    handleDeleteSession,
  };
}

export default useSidebar;
