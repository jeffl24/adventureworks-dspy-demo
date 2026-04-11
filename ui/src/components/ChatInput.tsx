import React, { useRef, useEffect } from 'react';
import { TextField, IconButton, Paper, Button, Typography, Box, Tooltip } from '@mui/material';
import SendIcon from '@mui/icons-material/Send';
import { useSelector } from 'react-redux';
import { RootState } from '../store';
import ReplayIcon from '@mui/icons-material/Replay';
import AttachFileIcon from '@mui/icons-material/AttachFile';
import FileAttachmentList from './FileAttachmentList';

interface ChatInputProps {
  inputValue: string;
  onKeyDown: (event: React.KeyboardEvent<HTMLInputElement>) => void;
  onInputChange: (event: React.ChangeEvent<HTMLTextAreaElement>) => void;
  onSend: () => void;
  onRegenerate: () => void;
  onFilesSelected?: (files: File[]) => void;
  selectedFiles: File[];
  onRemoveFile: (index: number) => void;
}

const ChatInput: React.FC<ChatInputProps> = ({
  inputValue,
  onKeyDown,
  onInputChange,
  onSend,
  onRegenerate,
  onFilesSelected,
  selectedFiles,
  onRemoveFile,
}) => {
  const inputRef = useRef<HTMLInputElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const { fatalErrors, retryableError } = useSelector((state: RootState) => state.error);
  const fatalErrorsCount = fatalErrors.length;

  // Focus on the input field when the component mounts
  useEffect(() => {
    if (inputRef.current) {
      inputRef.current.focus();
    }
  }, []);

  const handleFileSelect = (event: React.ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(event.target.files || []);
    const validTypes = ['image/jpeg', 'image/png', 'image/gif', 'image/webp'];

    const validFiles = files.filter(file => validTypes.includes(file.type));

    if (validFiles.length > 0) {
      // Append new files to existing ones
      onFilesSelected?.([...selectedFiles, ...validFiles]);
    }

    // Reset file input
    if (fileInputRef.current) {
      fileInputRef.current.value = '';
    }
  };

  return retryableError ? (
    <>
      <Typography
        variant="body1"
        sx={{ textAlign: "center", color: "white", fontSize: 14 }}
      >
        {retryableError.userMessage}
      </Typography>
      <Box sx={{
        display: 'flex',
        justifyContent: 'center', // Center the button horizontally
        // marginTop: 'auto', // Push this box to the bottom of the container
        paddingBottom: '40px', // Space from the bottom of the box
      }}>
        <Button
          onClick={onRegenerate}
          startIcon={(<ReplayIcon />)}
          sx={{
            color: "white",
            backgroundColor: "secondary.main",
            borderRadius: "50px",
            paddingLeft: '20px',
            paddingRight: '20px',
            boxShadow: 'none',
            '&:hover': {
              backgroundColor: "secondary.main",
              boxShadow: 'none',
            },
            "&.Mui-disabled": {
              backgroundColor: "primary.main"
            }
          }}
        >
          Regenerate
        </Button>
      </Box>
    </>
  ) : (
    <Box sx={{
      position: 'relative',
      width: '50%',  // Match Paper width
      margin: '0 auto',  // Center the entire component
      marginBottom: '40px' // Space for footer
    }}>
      <FileAttachmentList
        files={selectedFiles}
        onRemoveFile={onRemoveFile}
      />
      <Paper
        elevation={3}
        sx={{
          display: "flex",
          alignItems: "center",
          padding: "2px",
          borderRadius: "50px",
          width: "100%",  // Take full width of parent
          backgroundColor: "secondary.main",
        }}
      >
        {/* File Input (hidden) */}
        <input
          type="file"
          ref={fileInputRef}
          style={{ display: 'none' }}
          onChange={handleFileSelect}
          multiple
          accept=".jpg,.jpeg,.png,.gif,.webp"
          data-testid="file-input"
        />

        {/* File Upload Button */}
        <Tooltip title="Add images">
          <IconButton
            onClick={() => fileInputRef.current?.click()}
            sx={{ marginLeft: "8px" }}
          >
            <AttachFileIcon />
          </IconButton>
        </Tooltip>

        <TextField
          fullWidth
          multiline
          maxRows={4}
          placeholder={fatalErrorsCount > 0 ? fatalErrors[fatalErrorsCount - 1].userMessage : "Type your message..."}
          disabled={fatalErrorsCount > 0}
          value={inputValue}
          onChange={onInputChange}
          onKeyDown={onKeyDown}
          variant="outlined"
          sx={{
            backgroundColor: "secondary.main",
            borderRadius: "50px",
            "& fieldset": {
              border: "none", // Remove border
            },
            paddingLeft: "16px",

            // Target the textarea within TextField and hide the scrollbar
            "& .MuiInputBase-root": {
              "& textarea": {
                overflowY: "auto",
                "&::-webkit-scrollbar": {
                  display: "none",
                },
                msOverflowStyle: "none", // IE and Edge
                scrollbarWidth: "none", // Firefox
              },
            },
          }}
        />
        <IconButton
          onClick={onSend}
          disabled={!inputValue.trim()}
          sx={{ marginLeft: "8px" }}
          data-testid="submit-button"
        >
          <SendIcon />
        </IconButton>
      </Paper>
    </Box>
  );
};

export default ChatInput;