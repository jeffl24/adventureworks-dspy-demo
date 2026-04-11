import { useEffect, useState } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { useDispatch } from 'react-redux';
import { AppDispatch } from '../store';
import { updateSessionID } from '../redux/slices/sessionSlice';
import { getAuthorizedHeaders } from '../utils/authUtils';
import { fetchData } from '../services/apiService';
import { API_USER_SESSIONS } from '../constants';
import { Message, MessageType, Source, PlanningSession } from '../types';
import ChatArea from './ChatArea';
import { generateUUID } from '../utils/uuidUtils';

interface Session {
  question: string;
  answer: string;
  question_tokens: number;
  sources: Source[];
  queries: string[];
  requests: string[];
  planning_session?: PlanningSession;
}

interface SessionResponse {
  user_session: Session[];
}

const ChatContainer: React.FC = () => {
  const { sessionId } = useParams<{ sessionId: string }>();
  const navigate = useNavigate();
  const dispatch: AppDispatch = useDispatch();
  const [loadedMessages, setLoadedMessages] = useState<Message[]>([]);
  const [isLoading, setIsLoading] = useState(true);

  // Convert session data to chat messages
  const sessionToChat = (session: Session, index: number): Message[] => {
    return [
      {
        message: session.question,
        type: MessageType.USER,
        index: index,
      },
      {
        message: session.answer,
        type: MessageType.RESPONSE,
        index: index,
        sources: session.sources,
        queries: session.queries,
        requests: session.requests,
        message_tokens: session.question_tokens.toString(),
        planning_session: session.planning_session,
      },
    ];
  };

  // Load session data from API
  const loadSession = async (sessionIdToLoad: string) => {
    setIsLoading(true);
    
    try {
      const headers = await getAuthorizedHeaders();
      const data: SessionResponse = await fetchData(`${API_USER_SESSIONS}/${sessionIdToLoad}`, {
        method: "GET",
        headers
      });

      if (data && data.user_session) {
        const messages = data.user_session.flatMap((session, index) =>
          sessionToChat(session, index)
        );
        setLoadedMessages(messages);
      } else {
        // Session doesn't exist, start with empty messages
        setLoadedMessages([]);
      }
    } catch (error) {
      // Session doesn't exist or error loading, start with empty messages
      console.log(`Session ${sessionIdToLoad} not found or error loading, starting fresh`);
      setLoadedMessages([]);
    } finally {
      setIsLoading(false);
    }
  };

  // Effect to handle session ID changes from URL
  useEffect(() => {
    if (!sessionId) {
      // If no sessionId in URL, redirect to new session
      const newSessionId = generateUUID();
      navigate(`/chat/${newSessionId}`, { replace: true });
      return;
    }

    // Validate sessionId format (basic UUID validation)
    const uuidRegex = /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;
    if (!uuidRegex.test(sessionId)) {
      // Invalid session ID format, redirect to new session
      const newSessionId = generateUUID();
      navigate(`/chat/${newSessionId}`, { replace: true });
      return;
    }

    // Update Redux state to match URL
    dispatch(updateSessionID(sessionId));

    // Load session data
    loadSession(sessionId);
  }, [sessionId, navigate, dispatch]);

  // Show loading state while session is being loaded
  if (isLoading) {
    return (
      <div style={{ 
        display: 'flex', 
        justifyContent: 'center', 
        alignItems: 'center', 
        height: '100%',
        fontSize: '16px',
        color: '#666'
      }}>
        Loading session...
      </div>
    );
  }

  return <ChatArea loadedMessages={loadedMessages} />;
};

export default ChatContainer;
