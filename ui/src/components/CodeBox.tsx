import { Typography, Box, styled } from "@mui/material";
import { Prism as SyntaxHighlighter } from "react-syntax-highlighter";
import {
  materialDark,
  materialLight,
} from "react-syntax-highlighter/dist/esm/styles/prism";
import { useSelector } from "react-redux";
import { RootState } from "../store";

const StyledSyntaxHighlighter = styled(SyntaxHighlighter)(({ theme }) => ({
  "&::-webkit-scrollbar": {
    height: "10px",
  },
  "&::-webkit-scrollbar-thumb": {
    backgroundColor: "#888",
    borderRadius: "10px",
  },
  "&::-webkit-scrollbar-thumb:hover": {
    background: "#555",
  },
  "&::-webkit-scrollbar-track": {
    background: theme.palette.background.paper,
  },
}));

interface CodeBoxProps {
  language: string;
  children: React.ReactNode;
}

const CodeBox: React.FC<CodeBoxProps> = ({ language, children }) => {
  const { darkMode } = useSelector((state: RootState) => state.localSettings);

  return (
    <Box
      sx={{
        backgroundColor: "background.paper",
        borderRadius: "8px",
        overflow: "auto",
        padding: "8px",
        marginBottom: "16px",
        maxWidth: "100%", // Ensure it doesn't exceed parent container
        whiteSpace: "nowrap", // Prevent line wrapping for code blocks
      }}
    >
      {/* Header for code type */}
      <Typography
        variant="caption"
        sx={{
          color: "text.secondary",
          marginBottom: "8px",
          display: "block",
        }}
      >
        {language.toUpperCase()}
      </Typography>

      <StyledSyntaxHighlighter
        language={language}
        style={darkMode ? materialDark : materialLight}
        // {...props}
      >
        {String(children).replace(/\n$/, "")}{" "}
      </StyledSyntaxHighlighter>
    </Box>
  );
};

export default CodeBox;