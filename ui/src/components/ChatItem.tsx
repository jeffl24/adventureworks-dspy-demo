import { Avatar, Box, Paper, Typography } from "@mui/material";
import { Message, MessageType } from "../types";
import PersonIcon from "@mui/icons-material/Person";
import AnimatedDots from "./AnimatedDots";
import MarkdownTypography from "./MarkdownTypography";
import React, { useRef } from "react";
import SmartToyIcon from "@mui/icons-material/SmartToy";
import ChatItemInterface from "./ChatItemInterface";
import ErrorOutlineOutlinedIcon from "@mui/icons-material/ErrorOutlineOutlined";
import { useSelector } from "react-redux";
import { RootState } from "../store";

interface ChatItemProps {
  message: Message;
  isLastItem: boolean;
  onScrollToElement: (ref: React.RefObject<HTMLDivElement>) => void;
}

const ChatItem: React.FC<ChatItemProps> = ({
  message,
  isLastItem,
  onScrollToElement,
}) => {
  const { retryableError } = useSelector((state: RootState) => state.error);
  const { verbose_output } = useSelector(
    (state: RootState) => state.localSettings
  );

  const isProcessing = !message.message && !retryableError;
  const isInError = retryableError && isLastItem;
  const shouldShowChatInterface =
    message.type == MessageType.RESPONSE &&
    !retryableError &&
    (!isProcessing || !verbose_output);
  const itemRef = useRef<HTMLDivElement | null>(null);

  const renderErrorBox = (error_msg: string) => {
    return (
      <Box
        sx={{
          display: "flex",
          alignItems: "center",
          borderRadius: "14px",
          padding: "12px 20px",
          backgroundColor: "rgba(255, 0, 0, 0.07)",
          border: "1px solid #f44336",
        }}
      >
        {/* Icon */}
        <Box
          sx={{
            marginRight: "12px",
            display: "flex",
            alignItems: "center",
          }}
        >
          <ErrorOutlineOutlinedIcon color="error" />
        </Box>

        {/* Text */}
        <Typography variant="body1">{error_msg}</Typography>
      </Box>
    );
  };

  return (
    <Box
      ref={itemRef}
      sx={{
        display: "flex",
        marginTop: "16px",
        alignItems: "center",
        marginBottom: "16px",
      }}
    >
      {/* Icon */}
      <Avatar
        sx={{
          backgroundColor:
            message.type == MessageType.USER ? "#5E807F" : "#E4BB97",
          marginRight: "8px",
          alignSelf: "flex-start",
        }}
      >
        {message.type == MessageType.USER ? <PersonIcon /> : <SmartToyIcon />}
      </Avatar>

      <Paper
        elevation={0}
        sx={{
          padding: "2px 16px",
          borderRadius: "16px",
          backgroundColor: "rgba(0, 0, 0, 0)",
          display: "flex",
          flexDirection: "column",
          alignItems: "flex-start",
          position: "relative",
          width: "100%",
          overflow: "hidden",
          wordWrap: "break-word",
        }}
      >
        {isProcessing ? (
          <AnimatedDots />
        ) : isInError ? (
          renderErrorBox(retryableError.userMessage)
        ) : (
          // Response Message
          <MarkdownTypography markdown={message.message} />
        )}

        {/* Button(s)/Token Chip Section */}
        {shouldShowChatInterface && (
          <ChatItemInterface
            message={message}
            onScrollToElement={() => onScrollToElement(itemRef)}
          />
        )}
      </Paper>
    </Box>
  );
};

export default ChatItem;
