import { useEffect, useState } from "react";
import {
  Box,
  Chip,
  CircularProgress,
  IconButton,
  Tooltip,
} from "@mui/material";
import PictureAsPdfIcon from "@mui/icons-material/PictureAsPdf";
import TokenIcon from "@mui/icons-material/Token";
import ThumbDownIcon from "@mui/icons-material/ThumbDown";
import ThumbDownAltOutlinedIcon from "@mui/icons-material/ThumbDownAltOutlined";
import SignedUrlChip from "./SignedURLChip";
import { Message, MessageType } from "../types";
import FeedbackDialog from "./FeedbackDialog/FeedbackDialog";
import { useDispatch, useSelector } from "react-redux";
import { AppDispatch, RootState } from "../store";
import {
  MessageFeedbackRequestPayload,
  postMessageFeedback,
} from "../redux/thunks/feedbackThunks";
import usePollyTTS from "../hooks/usePollyTTS";
import VolumeUpIcon from "@mui/icons-material/VolumeUp";
import StopIcon from "@mui/icons-material/Stop";
import ViewListIcon from "@mui/icons-material/ViewList";
import CodeBlockListDialog from "./CodeBlockListDialog";

interface ChatItemInterfaceProps {
  message: Message;
  onScrollToElement: () => void;
}

const ChatItemInterface: React.FC<ChatItemInterfaceProps> = ({
  message,
  onScrollToElement,
}) => {
  const dispatch: AppDispatch = useDispatch();
  const [visibleSection, setVisibleSection] = useState<
    "none" | "chips" | "feedback"
  >("none");
  const [feedbackSubmitted, setFeedbackSubmitted] = useState<boolean>(false);
  const { sessionID, newSession } = useSelector(
    (state: RootState) => state.session
  );
  const [queryDialogOpen, setQueryDialogOpen] = useState<boolean>(false);
  const { requestPollyAudio, stopPlayback, isLoading, isPlaying, audioRef } =
    usePollyTTS();

  // You can determine if a response message has finished by checking if the used tokens have been updated.
  // The token update occurs at the end of the stream.
  const responseCompleted =
    message.type === MessageType.RESPONSE && !!message.message_tokens;

  const messageHasRequests = message.requests && message.requests.length > 0;
  const messageHasSources = message.sources && message.sources.length > 0;
  const messageHasQueries = message.queries && message.queries.length > 0;
  const showListDialog = messageHasQueries || messageHasRequests;
  const listDialogContent = messageHasRequests
    ? message.requests ?? []
    : messageHasQueries
    ? message.queries ?? []
    : [];


  // deduplicate the list of sources.
  // we don't have page numbers for our text-based documents so if multiple chunks are
  // referenced the user sees the same file listed multiple times.
  const deduped_sources =
    message.sources?.filter(
      (value, index, self) =>
        index ===
        self.findIndex(
          (t) =>
            t.source === value.source && t.page_number === value.page_number
        )
    ) || [];

  // Resets any open sessions on sessionID change (when chats are loaded/initialized)
  useEffect(() => {
    setVisibleSection("none");
  }, [sessionID]);

  const handleSourcesButtonClick = () => {
    setVisibleSection(visibleSection === "chips" ? "none" : "chips");
  };

  const handleFeedbackButtonClick = () => {
    setVisibleSection(visibleSection === "feedback" ? "none" : "feedback");
  };

  useEffect(() => {
    onScrollToElement();
  }, [visibleSection]);

  const handleSubmitFeedbackButtonClick = (feedback: string) => {
    let feedbackPayload: MessageFeedbackRequestPayload = {
      session_id: sessionID,
      message_index: message.index,
      state: "NEW",
      score: 0, // 0 for negative feedback
      comment: feedback,
      question: message.input || "",
      answer: message.message,
      chat_history: message.chat_history || [],
      context: message.context || [],
    };
    dispatch(postMessageFeedback(feedbackPayload));
    setFeedbackSubmitted(true);
  };

  const handleAudioPlaybackButtonClick = () => {
    if (isPlaying) {
      stopPlayback();
    } else {
      requestPollyAudio(message.message);
    }
  };

  const renderFeedbackIcon = () => {
    return feedbackSubmitted ? (
      <ThumbDownIcon sx={{ fontSize: 24 }} />
    ) : (
      <ThumbDownAltOutlinedIcon sx={{ fontSize: 24 }} />
    );
  };

  const renderAudioPlaybackIcon = () => {
    if (isLoading) {
      return (
        <div style={{ color: "white" }}>
          <CircularProgress size={24} color="inherit" />
        </div>
      );
    } else if (isPlaying) {
      return <StopIcon sx={{ fontSize: 24 }} />;
    } else {
      return <VolumeUpIcon sx={{ fontSize: 24 }} />;
    }
  };

  const handleOpenQueryDialog = () => setQueryDialogOpen(true);
  const handleCloseQueryDialog = () => setQueryDialogOpen(false);

  return (
    <>
      <Box
        sx={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          width: "100%",
          marginTop: "8px",
        }}
      >
        {/* Left-side buttons */}
        <Box sx={{ display: "flex", gap: "8px", flexGrow: 1 }}>
          {responseCompleted && (
            <>
              {/* Sources Button */}
              {messageHasSources && (
                <Tooltip title="Source(s)">
                  <IconButton
                    onClick={handleSourcesButtonClick}
                    sx={{
                      "&:hover": {
                        backgroundColor: "secondary.main",
                      },
                    }}
                  >
                    <PictureAsPdfIcon sx={{ fontSize: 24 }} />
                  </IconButton>
                </Tooltip>
              )}

              {/* List Dialog Button */}
              {showListDialog && (
                <Tooltip title={messageHasQueries ? "Queries" : "Requests"}>
                  <div>
                    <IconButton
                      onClick={handleOpenQueryDialog}
                      disabled={!responseCompleted}
                      sx={{
                        "&:hover": {
                          backgroundColor: "secondary.main",
                        },
                      }}
                      data-testid={messageHasQueries ? "QuerysButton" : "RequestsButton"}
                    >
                      <ViewListIcon sx={{ fontSize: 24 }} />
                    </IconButton>
                  </div>
                </Tooltip>
              )}

              {/* Feedback Button */}
              {newSession && (
                <Tooltip title="Incorrect response">
                  <div>
                    <IconButton
                      onClick={handleFeedbackButtonClick}
                      disabled={!responseCompleted || feedbackSubmitted}
                      sx={{
                        "&:hover": {
                          backgroundColor: "secondary.main",
                        },
                        ...(feedbackSubmitted && {
                          "&.Mui-disabled": {
                            backgroundColor: "primary.main",
                            color: "text.primary",
                            opacity: 1,
                          },
                        }),
                      }}
                    >
                      {renderFeedbackIcon()}
                    </IconButton>
                  </div>
                </Tooltip>
              )}

              {/* Text To Speech Button - Temporarily disabled */}
              {false && (
                <Tooltip title="Text-To-Speech">
                  <div>
                    <IconButton
                      onClick={handleAudioPlaybackButtonClick}
                      disabled={!responseCompleted}
                      sx={{
                        "&:hover": {
                          backgroundColor: "secondary.main",
                        },
                      }}
                      data-testid="TTSButton"
                    >
                      {renderAudioPlaybackIcon()}
                    </IconButton>
                  </div>
                </Tooltip>
              )}
            </>
          )}
        </Box>

        {/* Status Chip */}
        {message.status_message && !responseCompleted && (
          <Tooltip title="Response status">
            <Chip
              label={message.status_message}
              color="secondary"
              sx={{
                marginRight: "5px",
              }}
            />
          </Tooltip>
        )}

        {/* Token Chip */}
        {responseCompleted && (
          <Tooltip title="Token(s) used">
            <Chip
              icon={<TokenIcon />}
              label={message.message_tokens ?? "---"}
              color="secondary"
            />
          </Tooltip>
        )}
      </Box>

      {/* Source(s) */}
      {visibleSection === "chips" && (
        <Box sx={{ marginTop: "16px" }}>
          {deduped_sources.map((source, index) => (
            <SignedUrlChip key={index} source={source} />
          ))}
        </Box>
      )}

      {/* Feedback Form */}
      {visibleSection === "feedback" && (
        <FeedbackDialog
          onClose={() => setVisibleSection("none")}
          onSubmit={handleSubmitFeedbackButtonClick}
        ></FeedbackDialog>
      )}

      {/* Hidden audio element */}
      <audio ref={audioRef} style={{ display: "none" }} />

      <CodeBlockListDialog
        items={listDialogContent}
        title={messageHasQueries ? "SQL Queries" : "API Requests"}
        item_header={messageHasQueries ? "Query" : "Request"}
        language={messageHasQueries ? "sql" : "json"}
        open={queryDialogOpen}
        onClose={handleCloseQueryDialog}
      />
    </>
  );
};

export default ChatItemInterface;
