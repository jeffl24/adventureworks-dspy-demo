import { useRef, useEffect, useMemo, useState } from 'react';
import { Box, Chip, Stack, Typography } from '@mui/material';
import ChatInput from './ChatInput'; // Assuming ChatInput is in the same directory
import ChatItem from './ChatItem';

const EXAMPLE_PROMPTS: string[] = [
  'What were total sales by month last year?',
  'Show me a stacked bar chart of sales by territory by month for the most recent full quarter.',
  'Which sales territory had the highest revenue last year?',
  'Top 10 products by units sold in the most recent year.',
  'Which customers have placed the most orders?',
];
import PlanningStepsCard from './PlanningStepsCard';
import ChartDisplay from './ChartDisplay';
import useChat from '../hooks/useChat';
import { Message, PlanningStep } from '../types';
import { AppDispatch, RootState } from '../store';
import { useDispatch, useSelector } from 'react-redux';
import { setAutoScrollToBottom } from '../redux/slices/localSettingsSlice';
import React from 'react';

/**
 * Extract chart data from a planning step's detailed_results.
 * Returns the chart configuration if available.
 */
const extractChartData = (step: PlanningStep): { chartData: any; visualizationType: string } | null => {
  if (!step.detailed_results) return null;

  const details = typeof step.detailed_results === 'string'
    ? JSON.parse(step.detailed_results)
    : step.detailed_results;

  // Check for chart_data in the detailed results
  if (details.chart_data && Object.keys(details.chart_data).length > 0) {
    return {
      chartData: details.chart_data,
      visualizationType: details.visualization_type || step.agent_name
    };
  }

  return null;
};

interface ChatAreaInputProps {
  loadedMessages: Message[];
}

const ChatArea: React.FC<ChatAreaInputProps> = ({ loadedMessages }) => {
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);

  const {
    messages,
    inputValue,
    handleSendMessage,
    handleRegenerate,
    setInputValue,
  } = useChat(loadedMessages);

  const boxRef = useRef<HTMLDivElement | null>(null);
  const dispatch: AppDispatch = useDispatch();
  const autoScrollToBottom: boolean = useSelector((state: RootState) => state.localSettings.autoScrollToBottom)

  const scrollToBottom = () => {
    if (boxRef.current) {
      boxRef.current.scrollTo({
        top: boxRef.current.scrollHeight,
        behavior: 'smooth', // Smooth scroll effect
      });
    }
  };

  const scrollToElement = (elementRef: React.RefObject<HTMLDivElement>) => {
    if (boxRef.current && elementRef.current) {
      const container = boxRef.current;

      // Scroll to the element's top offset inside the box
      container.scrollTo({
        top: container.scrollHeight,
        behavior: 'smooth',
      });
    }
  };

  useEffect(() => {
    const handleUserScroll = () => {
      dispatch(setAutoScrollToBottom(false))
    };

    boxRef.current?.addEventListener('wheel', handleUserScroll);
    boxRef.current?.addEventListener('touchmove', handleUserScroll);

    // Cleanup on component unmount
    return () => {
      boxRef.current?.removeEventListener('wheel', handleUserScroll);
      boxRef.current?.removeEventListener('touchmove', handleUserScroll);
    };
  }, [])

  useEffect(() => {
    if (autoScrollToBottom) {
      scrollToBottom();
    }
  }, [messages, autoScrollToBottom]);

  const handleFilesSelected = (files: File[]) => {
    setSelectedFiles(files);
  };

  const handleRemoveFile = (index: number) => {
    console.log('Removing file at index:', index); // Add debugging
    setSelectedFiles(prevFiles => {
      const newFiles = prevFiles.filter((_, i) => i !== index);
      console.log('New files array:', newFiles); // Add debugging
      return newFiles;
    });
  };

  const handleSend = () => {
    handleSendMessage(inputValue.trim(), selectedFiles);
    // Clear selected files after sending
    setSelectedFiles([]);
  };

  const handleKeyDown = (event: React.KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "Enter" && !event.shiftKey && inputValue.trim()) {
      event.preventDefault();
      handleSend();
    }
  };

  const renderedMessages = useMemo(() => {
    return messages.map((message, index) => {
      // Extract chart data from planning session steps (if any)
      let chartInfo: { chartData: any; visualizationType: string } | null = null;
      if (message.planning_session?.steps) {
        // Find the first charting step with chart data
        for (const step of message.planning_session.steps) {
          if (step.agent_name === 'charting' && step.status === 'completed') {
            chartInfo = extractChartData(step);
            if (chartInfo) break;
          }
        }
      }

      return (
        <React.Fragment key={index}>
          {/* Render PlanningStepsCard for messages that have planning sessions */}
          {message.planning_session && (
            <PlanningStepsCard planningSession={message.planning_session} />
          )}

          {/* Render chart if available from charting agent */}
          {chartInfo && (
            <ChartDisplay
              chartData={chartInfo.chartData}
              visualizationType={chartInfo.visualizationType}
            />
          )}

          <ChatItem
            message={message}
            isLastItem={index === messages.length - 1}
            onScrollToElement={scrollToElement}
          />
        </React.Fragment>
      );
    });
  }, [messages]);

  return (
    <Box
      sx={{
        display: "flex",
        flexDirection: "column",
        justifyContent: "space-between",
        height: "calc(100% - 40px)",
        width: '100%',
        alignItems: 'center', // Center children horizontally
      }}
    >
      {/* Message Stack */}
      <Box
        ref={boxRef}
        sx={{
          flexGrow: 1,
          overflowY: "auto", // Scrollable area
          maxHeight: "calc(100vh - 180px)",
          width: '50%', // Constrain width of messages
          minWidth: '600px', // Minimum width
          // Hide the scrollbar
          "&::-webkit-scrollbar": {
            display: "none",
          },
          msOverflowStyle: "none", // IE and Edge
          scrollbarWidth: "none", // Firefox
          padding: 1
        }}
      >
        {messages.length === 0 ? (
          <Box
            sx={{
              display: 'flex',
              flexDirection: 'column',
              alignItems: 'center',
              justifyContent: 'center',
              height: '100%',
              gap: 3,
              textAlign: 'center',
            }}
          >
            <Typography variant="h5" sx={{ fontWeight: 500 }}>
              🚴 AdventureWorks SQL Chat
            </Typography>
            <Typography variant="body2" color="text.secondary" sx={{ maxWidth: 520 }}>
              Ask a question about Adventure Works Cycles sales, products, customers,
              or territories. Try one of these to get started:
            </Typography>
            <Stack spacing={1} sx={{ width: '100%', maxWidth: 560 }}>
              {EXAMPLE_PROMPTS.map((prompt) => (
                <Chip
                  key={prompt}
                  label={prompt}
                  variant="outlined"
                  onClick={() => handleSendMessage(prompt)}
                  sx={{
                    justifyContent: 'flex-start',
                    height: 'auto',
                    py: 1,
                    px: 1.5,
                    '& .MuiChip-label': {
                      whiteSpace: 'normal',
                      textAlign: 'left',
                    },
                  }}
                />
              ))}
            </Stack>
          </Box>
        ) : (
          renderedMessages
        )}
      </Box>

      {/* Chat Input - Full Width */}
      <Box sx={{ width: '100%' }}>
        <ChatInput
          inputValue={inputValue}
          onKeyDown={handleKeyDown}
          onInputChange={(e) => setInputValue(e.target.value)}
          onSend={handleSend}
          onRegenerate={handleRegenerate}
          onFilesSelected={handleFilesSelected}
          selectedFiles={selectedFiles}
          onRemoveFile={handleRemoveFile}
        />
      </Box>
    </Box>
  );
};

export default ChatArea;
