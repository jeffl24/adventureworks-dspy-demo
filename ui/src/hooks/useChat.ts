import { useEffect, useRef, useState } from 'react';
import { EventSourceMessage, EventStreamContentType, fetchEventSource } from '@microsoft/fetch-event-source';
import { Message, MessageType, PlanningSession, PlanningStep, PlanningStepStatus } from '../types';
import { API_HOST } from '../constants';
import { AppDispatch, RootState } from '../store';
import { useDispatch, useSelector } from 'react-redux';
import { updateTokenQuotaAndUsage } from '../redux/slices/tokenSlice';
import { addFatalError, clearRetryableError, setRetryableError } from '../redux/slices/errorSlice';
import { setAutoScrollToBottom } from '../redux/slices/localSettingsSlice';
import { setUserHasActiveChat } from '../redux/slices/uiStateSlice';

class RetryableError extends Error {
  status_code: number;

  constructor(message: string, status_code: number) {
    super(message);
    this.status_code = status_code;
  }
};

class FatalError extends Error { }

const ToolCallStatusMessageDict: Readonly<Record<string, string>> = {
  // SQL Agent
  sql_db_list_tables: "Identifying available tables...",
  sql_db_schema: "Determining table schema...",
  sql_db_query_checker: "Validating query...",
  sql_db_query: "Executing validated query...",

  // API Agent
  get_api_schema: "Reviewing API Schema...",
  gitlab_api_request: "Querying the API...",
  search_projects: "Searching projects...",

  // RAG Agent
  self_query_retriever: "Querying the Vector Store...",
};

const useChat = (loadedMessages: Message[]) => {
  const [inputValue, setInputValue] = useState("");
  const [messages, setMessages] = useState<Message[]>([]);
  const { sessionID } = useSelector((state: RootState) => state.session)
  const { verbose_output, requestConfig } = useSelector((state: RootState) => state.localSettings);
  const controllerRef = useRef<AbortController | null>(null);
  const dispatch: AppDispatch = useDispatch();

  // Utility function to update the last message
  const updateLastMessage = (updater: (lastMessage: Message) => Message) => {
    setMessages(prevMessages => [
      ...prevMessages.slice(0, -1),
      updater(prevMessages[prevMessages.length - 1])
    ]);
  };

  // Utility functions for planning session operations
  const updatePlanningSession = (session: PlanningSession, updates: Partial<PlanningSession>): PlanningSession => {
    return { ...session, ...updates };
  };

  const addPlanningStep = (session: PlanningSession, step: PlanningStep): PlanningSession => {
    return { ...session, steps: [...session.steps, step] };
  };

  const updatePlanningStep = (
    session: PlanningSession,
    stepNumber: number,
    agentName: string,
    updates: Partial<PlanningStep>
  ): PlanningSession => {
    const updatedSteps = session.steps.map(step => {
      if (step.step_number === stepNumber && step.agent_name === agentName) {
        return { ...step, ...updates };
      }
      return step;
    });
    return { ...session, steps: updatedSteps };
  };

  // Factory function for creating planning data handlers
  const createPlanningHandler = (handlerLogic: (parsedData: any, lastMessage: Message) => Message, requiresExistingSession = true) => {
    return (data: string) => {
      const parsedData = JSON.parse(data);
      updateLastMessage(lastMessage => {
        if (requiresExistingSession && !lastMessage.planning_session) return lastMessage;
        return handlerLogic(parsedData, lastMessage);
      });
    };
  };

  // Only update the chat when new messages are loaded from the sidebar
  useEffect(() => {
    // Close any open connections
    controllerRef.current?.abort();

    // Reset input
    setInputValue("");

    setMessages(loadedMessages);

    // Update UI flag(s)
    dispatch(setUserHasActiveChat(loadedMessages.length > 0))
  }, [loadedMessages]);

  const createDefaultResponseMessage = (index: number): Message => {
    return {
      message: "",
      type: MessageType.RESPONSE,
      index,
    }
  }

  const handleKeyDown = (event: React.KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "Enter") {
      if (inputValue.length == 0) {
        event.preventDefault();
      } else if (!event.shiftKey) {
        event.preventDefault();
        handleSendMessage(inputValue.trim());
      }
    }
  };

  const handleReceiveMessage = (data: string) => {
    const parsedData = JSON.parse(data);
    const updateData = {
      chunk: parsedData.answer || "",
      tool_name: parsedData.tool_name || "",
      tool_completed: parsedData.tool_completed || false
    };

    const { chunk, tool_name, tool_completed } = updateData;

    if (tool_name && tool_name in ToolCallStatusMessageDict) {
      updateLastMessage(lastMessage => ({
        ...lastMessage,
        type: MessageType.RESPONSE,
        status_message: ToolCallStatusMessageDict[tool_name],
      }));
      return;
    }

    if (chunk || tool_completed) {
      updateLastMessage(lastMessage => ({
        ...lastMessage,
        message: lastMessage.message + chunk,
        type: MessageType.RESPONSE,
        // Clear status message if tool completed, otherwise keep existing status
        status_message: tool_completed ? undefined : lastMessage.status_message,
      }));
    }
  };

  const handlePlanningStart = (data: string) => {
    const parsedData = JSON.parse(data);
    const { session_id, planning_info } = parsedData;

    updateLastMessage(lastMessage => {
      const planningSession: PlanningSession = {
        session_id: session_id || sessionID,
        original_query: planning_info?.original_query || lastMessage.input || "",
        current_query: planning_info?.current_query,
        max_turns: planning_info?.max_turns || 5,
        steps: [],
        status: 'active',
        start_time: Date.now(),
      };

      return {
        ...lastMessage,
        planning_session: planningSession,
      };
    });
  };

  const handleAgentSelected = createPlanningHandler((parsedData, lastMessage) => {
    const { agent_name, agent_description, selection_reasoning, step_number } = parsedData;

    const newStep: PlanningStep = {
      id: `${agent_name}-${step_number}-${Date.now()}`,
      agent_name,
      agent_description,
      selection_reasoning,
      status: PlanningStepStatus.IN_PROGRESS,
      step_number,
      timestamp: Date.now(),
    };

    const updatedPlanningSession = addPlanningStep(lastMessage.planning_session!, newStep);

    return {
      ...lastMessage,
      planning_session: updatedPlanningSession,
    };
  });

  const handleAgentCompleted = createPlanningHandler((parsedData, lastMessage) => {
    const { agent_name, success, results_summary, detailed_results, agent_answer, step_number, error } = parsedData;

    const stepUpdates = {
      status: success ? PlanningStepStatus.COMPLETED : PlanningStepStatus.ERROR,
      results_summary,
      detailed_results,
      agent_answer,
      error,
    };

    const updatedPlanningSession = updatePlanningStep(
      lastMessage.planning_session!,
      step_number,
      agent_name,
      stepUpdates
    );

    return {
      ...lastMessage,
      planning_session: updatedPlanningSession,
    };
  });

  const handlePlanningComplete = createPlanningHandler((parsedData, lastMessage) => {
    const { planning_session } = parsedData;

    const sessionUpdates = {
      status: planning_session?.status || 'completed' as const,
      end_time: Date.now(),
    };

    const updatedPlanningSession = updatePlanningSession(lastMessage.planning_session!, sessionUpdates);

    return {
      ...lastMessage,
      planning_session: updatedPlanningSession,
    };
  });

  const handleReceiveMetrics = (data: string) => {
    const parsedData = JSON.parse(data);
    const { question_tokens, month_to_date, quota, queries, requests, sources } = parsedData;

    if (question_tokens || queries || requests || sources) {
      updateLastMessage(lastMessage => ({
        ...lastMessage,
        message_tokens: question_tokens ? question_tokens.toString() : lastMessage.message_tokens,
        queries: queries || lastMessage.queries,
        requests: requests || lastMessage.requests,
        sources: sources || lastMessage.sources,
      }));
    }

    if (month_to_date && quota) {
      // Update user token usage state
      dispatch(updateTokenQuotaAndUsage({
        token_quota: quota,
        usage: month_to_date
      }));
    }
  };

  const handleReceiveError = (data: string) => {
    // Since error events contain metric data, need to update those as well
    handleReceiveMetrics(data);

    // Send Error Notification
    let parsedData = JSON.parse(data);

    const { status_code, message } = parsedData;

    if (status_code && message) {
      dispatch(
        setRetryableError({
          message: `${message}`,
          userMessage: "There was an issue processing your request.",
        })
      );
    };
  }

  const handleSendMessage = async (message: string, files: File[] = []) => {
    if (!message.trim()) return;

    setInputValue("");
    dispatch(clearRetryableError());

    // Create new message array with user's message
    const newMessages = [
      ...messages,
      {
        message,
        type: MessageType.USER,
        index: messages.length,
        input: message,
      },
      createDefaultResponseMessage(messages.length + 1),
    ];

    setMessages(newMessages);

    try {
      // Local-only mode: the API accepts unauthenticated requests.
      // Determine which endpoint to use based on presence of files
      const endpoint = files.length > 0
        ? `${API_HOST}/private/llm/stream`
        : `${API_HOST}/private/rag/stream`;

      const headers: HeadersInit = {};

      let body: string | FormData;
      // LangServe is very particular on the input keys. 
      // TODO: need to see how to control the outer property (input). Now if I change it
      // LangServe pukes a 422 error. The inner "input" property must be called that 
      // for some of the internal components.
      const payload = {
        input: {
          input: message,
        },
        config: {
          configurable: {
            session_id: sessionID,
            verbose_output,
            ...requestConfig
          }
        }
      };

      if (files.length > 0) {
        // Use FormData for multipart/form-data when sending files
        const formData = new FormData();
        formData.append('payload', JSON.stringify(payload));
        files.forEach(file => {
          formData.append('images', file);
        });
        body = formData;
      } else {
        // Use JSON for regular requests
        headers["Content-Type"] = "application/json";
        body = JSON.stringify(payload);
      }

      const controller = new AbortController();
      controllerRef.current = controller;

      dispatch(setAutoScrollToBottom(true));

      await fetchEventSource(endpoint, {
        signal: controller.signal,
        method: "POST",
        headers,
        body,
        async onopen(response: Response) {
          if (response.ok && response.headers.get('content-type')?.startsWith(EventStreamContentType)) {
            return;
          }

          if (response.status >= 400 && response.status < 500 && response.status !== 429) {
            throw new FatalError(response.statusText);
          } else {
            throw new RetryableError(response.statusText, response.status);
          }
        },
        onmessage(event: EventSourceMessage) {
          if (event.event === "data") {
            // Check if this is a planning event by parsing the data
            try {
              const parsedData = JSON.parse(event.data);
              if (parsedData.type === "planning_start") {
                handlePlanningStart(event.data);
              } else if (parsedData.type === "agent_selected") {
                handleAgentSelected(event.data);
              } else if (parsedData.type === "agent_completed") {
                handleAgentCompleted(event.data);
              } else if (parsedData.type === "final_answer" || parsedData.type === "planning_complete") {
                handlePlanningComplete(event.data);
              } else if (
                // Internal progress events - ignore, don't display as text
                parsedData.type === "chart_generation_start" ||
                parsedData.type === "chart_generation_complete" ||
                parsedData.type === "chart_generation_error"
              ) {
                // Chart generation events are internal progress indicators
                // The planning card already shows status via agent step
                // Don't display these as chat text
                return;
              } else {
                // Regular message handling
                handleReceiveMessage(event.data);
              }
            } catch (e) {
              // If parsing fails, treat as regular message
              handleReceiveMessage(event.data);
            }
          } else if (event.event === "end") {
            handleReceiveMetrics(event.data);
          } else if (event.event === "error") {
            handleReceiveError(event.data);
          }
        },
        onerror(err: Error) {
          if (err instanceof RetryableError) {
            handleReceiveError(JSON.stringify({
              message: err.message,
              status_code: err.status_code,
            }));
          } else {
            dispatch(
              addFatalError({
                message: err.message,
                userMessage: "The application has encountered a fatal error.",
              })
            );
          }
          throw err;
        },
        openWhenHidden: true,
      });
    } catch (error) {
      console.error("Error in handleSendMessage:", error);
      dispatch(
        addFatalError({
          message: error instanceof Error ? error.message : "Unknown error occurred",
          userMessage: "Failed to send message. Please try again.",
        })
      );
    }
  };

  const handleRegenerate = async () => {
    // Use previous user message for regeneration
    const { message, index } = messages[messages.length - 2];

    setInputValue("");
    dispatch(clearRetryableError());

    // Reset last (response) message
    updateLastMessage(() => createDefaultResponseMessage(index));

    // Resend the user message without files for regeneration
    await handleSendMessage(message);
  };

  return { messages, inputValue, handleKeyDown, handleSendMessage, handleRegenerate, setInputValue };
};

export default useChat;
