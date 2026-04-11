import React, { useState } from 'react';
import {
  Dialog,
  DialogTitle,
  DialogContent,
  IconButton,
  Box,
  Typography,
  Alert,
  Chip,
  Tooltip,
  useTheme,
  useMediaQuery,
} from '@mui/material';
import {
  Close as CloseIcon,
  ContentCopy as ContentCopyIcon,
  Search as SearchIcon,
  Check as CheckIcon,
} from '@mui/icons-material';
import { Prism as SyntaxHighlighter } from 'react-syntax-highlighter';
import {
  materialDark,
  vs,
} from 'react-syntax-highlighter/dist/esm/styles/prism';
import { useSelector } from 'react-redux';
import { RootState } from '../store';


// Query type definitions - extensible for future query types
export type QueryType = 'elasticsearch' | 'sql';

export interface QueryData {
  query: string;
  results: string;
  metadata?: {
    execution_time_ms?: number;
    analysis_summary?: string;
    attempt_details?: string[];
    [key: string]: any;
  };
}

interface QueryInspectorProps {
  open: boolean;
  onClose: () => void;
  queryType: QueryType;
  queryData: QueryData;
}

// Enhanced utility to handle both string and object inputs for JSON formatting
const formatResultsData = (input: any): string => {
  try {
    // If input is already an object, stringify it directly
    if (typeof input === 'object' && input !== null) {
      return JSON.stringify(input, null, 2);
    }

    // If input is a string, try to parse and re-format it
    const stringInput = String(input || '');

    // If it looks like it might be JSON, try to parse it
    if (stringInput.trim().startsWith('{') || stringInput.trim().startsWith('[')) {
      try {
        const parsed = JSON.parse(stringInput);
        return JSON.stringify(parsed, null, 2);
      } catch (parseError) {
        // If parsing fails, fall back to the original approach
        return tryPrettyPrintJsonFallback(stringInput);
      }
    }

    // For non-JSON strings, return as-is
    return stringInput;
  } catch (error) {
    return String(input || '');
  }
};

// Fallback for the original string-based JSON formatting
const tryPrettyPrintJsonFallback = (input: string): string => {
  try {
    const lastBraceIndex = input.lastIndexOf('}');
    if (lastBraceIndex === -1) {
      return input;
    }

    const jsonPart = input.substring(0, lastBraceIndex + 1);
    const remainingPart = input.substring(lastBraceIndex + 1);

    const parsed = JSON.parse(jsonPart);
    const prettyJson = JSON.stringify(parsed, null, 2);
    return prettyJson + remainingPart;
  } catch (error) {
    return input;
  }
};

// Query type configurations - easily extensible
const QUERY_TYPE_CONFIG = {
  elasticsearch: {
    title: 'Elasticsearch Query Inspector',
    icon: SearchIcon,
    queryLanguage: 'json',
    queryLabel: 'Elasticsearch Query',
    resultsLabel: 'Query Results',
    color: 'primary' as const,
  },
  sql: {
    title: 'SQL Query Inspector',
    icon: SearchIcon,
    queryLanguage: 'sql',
    queryLabel: 'SQL Query',
    resultsLabel: 'Query Results',
    color: 'primary' as const,
  },
  // Future query types can be added here:
  // graphql: { ... },
} as const;

const QueryInspector: React.FC<QueryInspectorProps> = ({
  open,
  onClose,
  queryType,
  queryData,
}) => {
  const [copiedQuery, setCopiedQuery] = useState(false);
  const [copiedResults, setCopiedResults] = useState(false);
  const { darkMode } = useSelector((state: RootState) => state.localSettings);

  const theme = useTheme();
  const isMobile = useMediaQuery(theme.breakpoints.down('md'));

  const config = QUERY_TYPE_CONFIG[queryType];
  const IconComponent = config.icon;

  // Extract data from queryData
  const {
    query = '',
    results = '',
    metadata = {},
  } = queryData;

  // Debug logging to help troubleshoot data issues
  console.log('QueryInspector data:', {
    queryType,
    hasQuery: !!query,
    hasResults: !!results,
    resultsType: typeof results,
    metadata
  });

  const {
    // execution_time_ms = 0, // commented out to sidestep build error
    analysis_summary = '',
    attempt_details = [],
  } = metadata;

  // Check if results are truncated
  const isTruncated = analysis_summary?.includes('truncated') ||
    analysis_summary?.includes('TRUNCATED') ||
    formatResultsData(results).includes('[TRUNCATED');

  // Parse and format query for display
  let formattedQuery = query || '';
  let queryParseError = false;

  if (config.queryLanguage === 'json' && query) {
    try {
      const parsed = JSON.parse(query);
      formattedQuery = JSON.stringify(parsed, null, 2);
    } catch (e) {
      queryParseError = true;
      // Keep original query if parsing fails
    }
  }

  const handleCopyQuery = async () => {
    try {
      await navigator.clipboard.writeText(formattedQuery);
      setCopiedQuery(true);
      setTimeout(() => setCopiedQuery(false), 2000);
    } catch (err) {
      console.error('Failed to copy query:', err);
    }
  };

  const handleCopyResults = async () => {
    try {
      await navigator.clipboard.writeText(formatResultsData(results));
      setCopiedResults(true);
      setTimeout(() => setCopiedResults(false), 2000);
    } catch (err) {
      console.error('Failed to copy results:', err);
    }
  };

  const handleKeyDown = (event: React.KeyboardEvent) => {
    if (event.key === 'Escape') {
      onClose();
    }
  };

  return (
    <Dialog
      open={open}
      onClose={onClose}
      maxWidth={false}
      fullWidth
      PaperProps={{
        sx: {
          width: isMobile ? '100vw' : '95vw',
          height: isMobile ? '100vh' : '90vh',
          maxWidth: 'none',
          maxHeight: 'none',
          m: isMobile ? 0 : 1,
        },
      }}
      onKeyDown={handleKeyDown}
    >
      <DialogTitle
        sx={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          pb: 1,
          px: isMobile ? 2 : 3,
          py: isMobile ? 1.5 : 2,
        }}
      >
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
          <IconComponent sx={{ color: `${config.color}.main` }} />
          <Typography variant={isMobile ? "subtitle1" : "h6"} sx={{ fontWeight: 600 }}>
            {config.title}
          </Typography>
        </Box>
        <IconButton onClick={onClose} size="small">
          <CloseIcon />
        </IconButton>
      </DialogTitle>

      <DialogContent sx={{ p: 0, height: '100%', overflow: 'hidden' }}>
        {/* Metadata Section */}
        <Box sx={{
          p: 2,
          backgroundColor: darkMode ? 'grey.900' : 'grey.50',
          borderBottom: 1,
          borderColor: 'divider'
        }}>
          <Box sx={{ display: 'flex', gap: 1, flexWrap: 'wrap', alignItems: 'center' }}>
            {attempt_details.length > 1 && (
              <Chip
                label={`${attempt_details.length} attempts`}
                size="small"
                color="warning"
                variant="outlined"
              />
            )}
            {isTruncated && (
              <Chip
                label="Results Truncated"
                size="small"
                color="warning"
                variant="filled"
              />
            )}
          </Box>
        </Box>

        {/* Main Content - Responsive Layout */}
        <Box
          sx={{
            display: 'flex',
            flexDirection: isMobile ? 'column' : 'row',
            height: 'calc(100% - 80px)', // Account for metadata section
            overflow: 'hidden',
          }}
        >
          {/* Query Panel */}
          <Box
            sx={{
              width: isMobile ? '100%' : '40%',
              height: isMobile ? '50%' : '100%',
              borderRight: isMobile ? 0 : 1,
              borderBottom: isMobile ? 1 : 0,
              borderColor: 'divider',
              display: 'flex',
              flexDirection: 'column',
              position: 'relative',
            }}
          >
            {/* Floating Copy Button */}
            <Tooltip title={copiedQuery ? 'Copied!' : 'Copy Query'}>
              <IconButton
                onClick={handleCopyQuery}
                size="small"
                sx={{
                  position: 'absolute',
                  bottom: 16,
                  right: 35,
                  zIndex: 10,
                  backgroundColor: copiedQuery ? 'success.main' : 'primary.main',
                  color: copiedQuery ? 'success.contrastText' : 'primary.contrastText',
                  '&:hover': {
                    backgroundColor: copiedQuery ? 'success.dark' : 'primary.dark',
                  },
                  transition: 'all 0.2s ease-in-out',
                }}
              >
                {copiedQuery ? <CheckIcon fontSize="small" /> : <ContentCopyIcon fontSize="small" />}
              </IconButton>
            </Tooltip>

            {/* Query Header */}
            <Box
              sx={{
                p: isMobile ? 1.5 : 2,
                backgroundColor: darkMode ? 'grey.800' : 'grey.100',
                borderBottom: 1,
                borderColor: 'divider',
              }}
            >
              <Typography
                variant="subtitle1"
                fontWeight={600}
                sx={{ color: darkMode ? 'grey.100' : 'grey.900' }}
              >
                {config.queryLabel}
              </Typography>
            </Box>

            {/* Query Content */}
            <Box
              sx={{
                flex: 1,
                overflow: 'auto',
                p: 1,
              }}
            >
              {queryParseError && (
                <Alert
                  severity="warning"
                  sx={{
                    mb: 2,
                    backgroundColor: darkMode ? 'warning.dark' : '#FFFFFF',
                    color: darkMode ? 'warning.contrastText' : 'warning.dark',
                    '& .MuiAlert-icon': {
                      color: darkMode ? 'white' : undefined,
                    },
                  }}
                >
                  Query may be malformed - showing as-is
                </Alert>
              )}
              {formattedQuery ? (
                <SyntaxHighlighter
                  language={config.queryLanguage}
                  style={darkMode ? materialDark : vs}
                  customStyle={{
                    margin: 0,
                    fontSize: isMobile ? '12px' : '13px',
                    padding: '12px',
                    borderRadius: '4px',
                    fontFamily: '"JetBrains Mono", "Fira Code", "SF Mono", Monaco, Inconsolata, "Roboto Mono", "Source Code Pro", Menlo, Consolas, "DejaVu Sans Mono", monospace',
                  }}
                  codeTagProps={{
                    style: {
                      whiteSpace: 'pre-wrap',
                      wordBreak: 'break-word',
                      overflowWrap: 'break-word',
                    }
                  }}
                  wrapLongLines
                >
                  {formattedQuery}
                </SyntaxHighlighter>
              ) : (
                <Typography color="text.secondary" sx={{ p: 2 }}>
                  No query data available
                </Typography>
              )}
            </Box>
          </Box>

          {/* Results Panel */}
          <Box
            sx={{
              width: isMobile ? '100%' : '60%',
              height: isMobile ? '50%' : '100%',
              display: 'flex',
              flexDirection: 'column',
              position: 'relative',
            }}
          >
            {/* Floating Copy Button */}
            <Tooltip title={copiedResults ? 'Copied!' : 'Copy Results'}>
              <IconButton
                onClick={handleCopyResults}
                size="small"
                sx={{
                  position: 'absolute',
                  bottom: 16,
                  right: 35,
                  zIndex: 10,
                  backgroundColor: copiedResults ? 'success.main' : 'primary.main',
                  color: copiedResults ? 'success.contrastText' : 'primary.contrastText',
                  '&:hover': {
                    backgroundColor: copiedResults ? 'success.dark' : 'primary.dark',
                  },
                  transition: 'all 0.2s ease-in-out',
                }}
              >
                {copiedResults ? <CheckIcon fontSize="small" /> : <ContentCopyIcon fontSize="small" />}
              </IconButton>
            </Tooltip>

            {/* Results Header */}
            <Box
              sx={{
                p: isMobile ? 1.5 : 2,
                backgroundColor: darkMode ? 'grey.800' : 'grey.100',
                borderBottom: 1,
                borderColor: 'divider',
              }}
            >
              <Typography
                variant="subtitle1"
                fontWeight={600}
                sx={{ color: darkMode ? 'grey.100' : 'grey.900' }}
              >
                {config.resultsLabel}
              </Typography>
            </Box>

            {/* Results Content */}
            <Box sx={{
              flex: 1,
              overflow: 'auto',
              p: 1,
            }}>
              {isTruncated && (
                <Alert
                  severity="info"
                  sx={{
                    mb: 2,
                    backgroundColor: darkMode ? 'info.dark' : '#FFFFFF',
                    color: darkMode ? '#FFFFFF' : 'info.main',
                    '& .MuiAlert-icon': {
                      color: darkMode ? 'white' : undefined,
                    },
                  }}
                >
                  Results have been truncated due to size limits.
                </Alert>
              )}
              {results ? (
                <SyntaxHighlighter
                  language="json"
                  style={darkMode ? materialDark : vs}
                  customStyle={{
                    margin: 0,
                    fontSize: isMobile ? '12px' : '13px',
                    padding: '12px',
                    borderRadius: '4px',
                    fontFamily: '"JetBrains Mono", "Fira Code", "SF Mono", Monaco, Inconsolata, "Roboto Mono", "Source Code Pro", Menlo, Consolas, "DejaVu Sans Mono", monospace',
                    whiteSpace: 'pre-wrap',
                    wordBreak: 'break-word',
                    overflowWrap: 'break-word',
                  }}
                  codeTagProps={{
                    style: {
                      whiteSpace: 'pre-wrap',
                      wordBreak: 'break-word',
                      overflowWrap: 'break-word',
                    }
                  }}
                  wrapLongLines={true}
                  wrapLines={true}
                >
                  {formatResultsData(results)}
                </SyntaxHighlighter>
              ) : (
                <Typography color="text.secondary" sx={{ p: 2 }}>
                  No results data available
                </Typography>
              )}
            </Box>
          </Box>
        </Box>
      </DialogContent>
    </Dialog>
  );
};

export default QueryInspector;
