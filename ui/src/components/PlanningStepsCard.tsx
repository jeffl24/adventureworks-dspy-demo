import React, { useState } from 'react';
import {
  Box,
  Card,
  CardContent,
  Typography,
  Accordion,
  AccordionSummary,
  AccordionDetails,
  Chip,
  Collapse,
  IconButton,
  Divider,
  Button,
  useTheme
} from '@mui/material';
import {
  ExpandMore as ExpandMoreIcon,
  CheckCircle as CheckCircleIcon,
  Pending as PendingIcon,
  RadioButtonUnchecked as RadioButtonUncheckedIcon,
  Error as ErrorIcon,
  MoreHoriz as MoreHorizIcon,
  Search as SearchIcon
} from '@mui/icons-material';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { PlanningSession, PlanningStepStatus } from '../types';
import QueryInspector, { QueryData, QueryType } from './QueryInspector';

// Constants
const STEP_COLORS = {
  [PlanningStepStatus.COMPLETED]: '#4caf50',
  [PlanningStepStatus.IN_PROGRESS]: '#ff9800',
  [PlanningStepStatus.ERROR]: '#f44336',
  [PlanningStepStatus.PENDING]: '#9e9e9e',
} as const;

const STEP_ICONS = {
  [PlanningStepStatus.COMPLETED]: CheckCircleIcon,
  [PlanningStepStatus.IN_PROGRESS]: RadioButtonUncheckedIcon,
  [PlanningStepStatus.ERROR]: ErrorIcon,
  [PlanningStepStatus.PENDING]: RadioButtonUncheckedIcon,
} as const;

const SESSION_STATUS_TEXT = {
  active: 'Working on it...',
  completed: '✅ Analysis complete',
  error: '❌ Analysis encountered an error',
  needs_clarification: '❓ Need clarification',
} as const;

// Shared accordion styles
const ACCORDION_BASE_STYLES = {
  mb: 1,
  '&:before': { display: 'none' },
  boxShadow: 'none',
  border: '1px solid rgba(0, 0, 0, 0.12)',
  borderRadius: '8px !important',
  '&.Mui-expanded': {
    margin: '0 0 8px 0',
  },
} as const;

const ACCORDION_SUMMARY_STYLES = {
  minHeight: 48,
  '&.Mui-expanded': {
    minHeight: 48,
  },
  '& .MuiAccordionSummary-content': {
    margin: '8px 0',
    alignItems: 'center',
  },
} as const;

const CONTENT_BOX_STYLES = {
  display: 'flex',
  alignItems: 'center',
  gap: 2,
  width: '100%',
} as const;

interface PlanningStepsCardProps {
  planningSession: PlanningSession;
}

const PlanningStepsCard: React.FC<PlanningStepsCardProps> = ({ planningSession }) => {
  const theme = useTheme();
  const [isMinimized, setIsMinimized] = useState(false);
  const [expandedStep, setExpandedStep] = useState<string | false>(false);
  const [queryInspectorOpen, setQueryInspectorOpen] = useState(false);
  const [selectedQueryData, setSelectedQueryData] = useState<QueryData | null>(null);
  const [selectedQueryStep, setSelectedQueryStep] = useState<any>(null);
  const [reasoningVisibility, setReasoningVisibility] = useState<Record<string, boolean>>({});
  const [agentAnswerVisibility, setAgentAnswerVisibility] = useState<Record<string, boolean>>({});

  // Helper functions
  const getStepDisplay = (status: PlanningStepStatus) => {
    const IconComponent = STEP_ICONS[status];
    const color = STEP_COLORS[status];
    return {
      icon: <IconComponent sx={{ color, fontSize: 20 }} />,
      color,
    };
  };

  const handleStepExpand = (stepId: string) => (_event: React.SyntheticEvent, isExpanded: boolean) => {
    setExpandedStep(isExpanded ? stepId : false);

    // Initialize reasoning visibility when accordion opens (if not already set)
    if (isExpanded && !(stepId in reasoningVisibility)) {
      const step = planningSession.steps.find(s => s.id === stepId);
      if (step && step.selection_reasoning) {
        // Show reasoning by default if no agent answer exists, hide if agent answer exists
        setReasoningVisibility(prev => ({
          ...prev,
          [stepId]: !step.agent_answer
        }));
      }
    }

    // Initialize agent answer visibility when accordion opens (if not already set)
    if (isExpanded && !(stepId in agentAnswerVisibility)) {
      const step = planningSession.steps.find(s => s.id === stepId);
      if (step && step.agent_answer) {
        // Agent answer should be visible by default
        setAgentAnswerVisibility(prev => ({
          ...prev,
          [stepId]: true
        }));
      }
    }
  };

  const getSessionStatusText = () => {
    return SESSION_STATUS_TEXT[planningSession.status] || SESSION_STATUS_TEXT.active;
  };

  // Check if a step is an Elasticsearch step with query data
  const isElasticsearchStep = (_step: any) => {
    return false;
    // return step.agent_name === 'elasticsearch' && step.detailed_results;
  };

  // Check if a step is a SQL agent step with query data
  const isSQLStep = (step: any) => {
    return (step.agent_name === 'sql' || step.agent_name === 'sql_agent') && step.detailed_results;
  };

  // Extract query data from step for the inspector
  const extractQueryData = (step: any): QueryData | null => {
    if (isElasticsearchStep(step)) {
      return extractElasticsearchQueryData(step);
    } else if (isSQLStep(step)) {
      return extractSQLQueryData(step);
    }
    return null;
  };

  // Extract Elasticsearch query data
  const extractElasticsearchQueryData = (step: any): QueryData | null => {
    try {
      const detailedResults = typeof step.detailed_results === 'string'
        ? JSON.parse(step.detailed_results)
        : step.detailed_results;

      return {
        query: detailedResults.elasticsearch_query || '',
        results: detailedResults.elasticsearch_results || detailedResults.query_results || '',
        metadata: {
          execution_time_ms: detailedResults.query_time_ms || 0,
          analysis_summary: detailedResults.analysis_summary || '',
          attempt_details: detailedResults.attempt_details || [],
        },
      };
    } catch (error) {
      console.error('Error extracting Elasticsearch query data:', error);
      return null;
    }
  };

  // Extract SQL query data
  const extractSQLQueryData = (step: any): QueryData | null => {
    try {
      const detailedResults = typeof step.detailed_results === 'string'
        ? JSON.parse(step.detailed_results)
        : step.detailed_results;

      return {
        query: detailedResults.sql_query || detailedResults.query || '',
        results: detailedResults.query_results || detailedResults.results || '',
        metadata: {
          execution_time_ms: detailedResults.execution_time_ms || detailedResults.query_time_ms || 0,
          analysis_summary: detailedResults.analysis_summary || detailedResults.analysis || '',
          attempt_details: detailedResults.attempt_details || [],
          error_details: detailedResults.error_details || detailedResults.error || '',
          schema_info: detailedResults.schema_info || '',
        },
      };
    } catch (error) {
      console.error('Error extracting SQL query data:', error);
      return null;
    }
  };

  // Handle opening the query inspector
  const handleOpenQueryInspector = (step: any) => {
    const queryData = extractQueryData(step);
    if (queryData) {
      setSelectedQueryData(queryData);
      setSelectedQueryStep(step);
      setQueryInspectorOpen(true);
    }
  };

  // Get the query type for a step
  const getQueryType = (step: any): QueryType => {
    if (isElasticsearchStep(step)) {
      return 'elasticsearch';
    } else if (isSQLStep(step)) {
      return 'sql';
    }
    return 'sql'; // default fallback
  };

  // Check if a step has query data that can be inspected
  const hasQueryData = (step: any) => {
    return isElasticsearchStep(step) || isSQLStep(step);
  };

  // Handle closing the query inspector
  const handleCloseQueryInspector = () => {
    setQueryInspectorOpen(false);
    setSelectedQueryData(null);
    setSelectedQueryStep(null);
  };

  // Helper function for reasoning visibility
  const isReasoningVisible = (stepId: string, _step: any) => {
    // Check if we have explicit state for this step
    if (stepId in reasoningVisibility) {
      return reasoningVisibility[stepId];
    }

    // Default to false if no explicit state (will be set when accordion opens)
    return false;
  };

  const toggleReasoningVisibility = (stepId: string) => {
    const step = planningSession.steps.find(s => s.id === stepId);
    setReasoningVisibility(prev => ({
      ...prev,
      [stepId]: !isReasoningVisible(stepId, step)
    }));
  };

  // Helper function for agent answer visibility
  const isAgentAnswerVisible = (stepId: string, _step: any) => {
    // Check if we have explicit state for this step
    if (stepId in agentAnswerVisibility) {
      return agentAnswerVisibility[stepId];
    }

    // Default to true if no explicit state (agent answer should be visible by default)
    return true;
  };

  const toggleAgentAnswerVisibility = (stepId: string) => {
    const step = planningSession.steps.find(s => s.id === stepId);
    setAgentAnswerVisibility(prev => ({
      ...prev,
      [stepId]: !isAgentAnswerVisible(stepId, step)
    }));
  };

  // Render helper functions
  const renderChip = (status: PlanningStepStatus, label?: string) => {
    const { color } = getStepDisplay(status);
    return (
      <Chip
        label={label || status.replace('_', ' ')}
        size="small"
        sx={{
          backgroundColor: `${color}20`,
          color,
          fontWeight: 500,
          textTransform: 'capitalize',
        }}
      />
    );
  };

  const renderAccordionContent = (
    icon: React.ReactNode,
    title: string,
    subtitle?: string,
    status?: PlanningStepStatus,
    chipLabel?: string
  ) => (
    <Box sx={CONTENT_BOX_STYLES}>
      {icon}
      <Box sx={{ flexGrow: 1 }}>
        <Typography variant="body1" sx={{ fontWeight: 500 }}>
          {title}
        </Typography>
        {subtitle && (
          <Typography variant="body2" color="text.secondary">
            {subtitle}
          </Typography>
        )}
      </Box>
      {status && renderChip(status, chipLabel)}
    </Box>
  );

  return (
    <Box sx={{ mb: 2, mx: 'auto', maxWidth: '100%' }}>
      <Card
        elevation={2}
        sx={{
          backgroundColor: `${theme.palette.info.main}0D`, // 0D = 5% opacity in hex
          border: `1px solid ${theme.palette.info.main}33`, // 33 = 20% opacity in hex
          borderRadius: 2,
        }}
      >
        <CardContent sx={{ pb: isMinimized ? 2 : 1 }}>
          {/* Header */}
          <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', mb: 2 }}>
            <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
              {/*<PsychologyIcon sx={{ color: theme.palette.info.main, fontSize: 24 }} />*/}
              <Typography variant="h6" sx={{ color: theme.palette.info.main, fontWeight: 600 }}>
                {getSessionStatusText()}
              </Typography>
            </Box>
            <IconButton
              size="small"
              onClick={() => setIsMinimized(!isMinimized)}
              sx={{ color: theme.palette.info.main }}
            >
              <ExpandMoreIcon sx={{
                transform: isMinimized ? 'rotate(0deg)' : 'rotate(180deg)',
                transition: 'transform 0.2s'
              }} />
            </IconButton>
          </Box>

          <Collapse in={!isMinimized}>
            {/* Query Consideration Accordion - Always show as first entry */}
            <Divider sx={{ mb: 2 }} />
            <Accordion sx={ACCORDION_BASE_STYLES}>
              <AccordionSummary
                expandIcon={planningSession.current_query ? <ExpandMoreIcon /> : null}
                sx={ACCORDION_SUMMARY_STYLES}
              >
                {renderAccordionContent(
                  planningSession.current_query ?
                    <CheckCircleIcon sx={{ color: STEP_COLORS[PlanningStepStatus.COMPLETED], fontSize: 20 }} />
                    : <PendingIcon sx={{ color: theme.palette.info.main, fontSize: 20 }} />,
                  planningSession.current_query ? "Analyzed your request" : "Considering your request...",
                  "", // unused subtitle
                  planningSession.current_query ? PlanningStepStatus.COMPLETED : PlanningStepStatus.IN_PROGRESS,
                  planningSession.current_query ? "ready" : "processing"
                )}
              </AccordionSummary>
              {planningSession.current_query && (
                <AccordionDetails sx={{ pt: 0 }}>
                  <Box sx={{ backgroundColor: 'rgba(0, 0, 0, 0.02)', p: 2, borderRadius: 1 }}>
                    <Typography variant="body2" color="text.secondary">
                      {planningSession.current_query}
                    </Typography>
                  </Box>
                </AccordionDetails>
              )}
            </Accordion>

            {/* Steps */}
            {planningSession.steps.length > 0 && (
              <Box>
                {planningSession.steps.map((step) => (
                  <Accordion
                    key={step.id}
                    expanded={expandedStep === step.id}
                    onChange={handleStepExpand(step.id)}
                    sx={ACCORDION_BASE_STYLES}
                  >
                    <AccordionSummary
                      expandIcon={(step.selection_reasoning || step.agent_answer) ? <ExpandMoreIcon /> : null}
                      sx={ACCORDION_SUMMARY_STYLES}
                    >
                      {renderAccordionContent(
                        getStepDisplay(step.status).icon,
                        step.results_summary || step.agent_description,
                        "", // unused subtitle
                        step.status
                      )}
                    </AccordionSummary>
                    {(step.selection_reasoning || step.agent_answer) && (
                      <AccordionDetails sx={{ pt: 0 }}>
                        <Box sx={{ backgroundColor: 'rgba(0, 0, 0, 0.02)', p: 2, borderRadius: 1 }}>
                          {/* Selection Reasoning - Conditional visibility with toggle */}
                          {step.selection_reasoning && (
                            <Box sx={{ mb: 2 }}>
                              <Box
                                sx={{
                                  cursor: 'pointer',
                                  display: 'flex',
                                  alignItems: 'center',
                                  mb: 1,
                                  '&:hover': {
                                    backgroundColor: 'rgba(0, 0, 0, 0.04)'
                                  },
                                  p: 0.5,
                                  borderRadius: 1,
                                  transition: 'background-color 0.2s'
                                }}
                                onClick={() => toggleReasoningVisibility(step.id)}
                              >
                                <ExpandMoreIcon sx={{
                                  transform: isReasoningVisible(step.id, step) ? 'rotate(180deg)' : 'rotate(0deg)',
                                  transition: 'transform 0.2s',
                                  fontSize: 20,
                                  mr: 0.5,
                                  color: theme.palette.info.main
                                }} />
                                <Typography variant="subtitle2" sx={{
                                  fontWeight: 600,
                                  color: theme.palette.info.main,
                                  textTransform: 'uppercase',
                                  fontSize: '0.75rem',
                                  letterSpacing: '0.5px'
                                }}>
                                  Why this step was selected
                                </Typography>
                              </Box>
                              <Collapse in={isReasoningVisible(step.id, step)}>
                                <Box sx={{
                                  pl: 3,
                                  '& p': { mb: 1 },
                                  '& p:last-child': { mb: 0 },
                                  '& ul, & ol': { pl: 2, mb: 1 },
                                  '& li': { mb: 0.5 },
                                  '& code': {
                                    backgroundColor: 'rgba(0, 0, 0, 0.1)',
                                    padding: '2px 4px',
                                    borderRadius: '4px',
                                    fontSize: '0.875em'
                                  },
                                  '& pre': {
                                    backgroundColor: 'rgba(0, 0, 0, 0.05)',
                                    p: 1,
                                    borderRadius: 1,
                                    overflow: 'auto'
                                  }
                                }}>
                                  <ReactMarkdown remarkPlugins={[remarkGfm]}>
                                    {step.selection_reasoning}
                                  </ReactMarkdown>
                                </Box>
                              </Collapse>
                            </Box>
                          )}

                          {/* Agent Answer Section - Collapsible with toggle */}
                          {step.agent_answer && (
                            <Box sx={{ mb: 2 }}>
                              <Box
                                sx={{
                                  cursor: 'pointer',
                                  display: 'flex',
                                  alignItems: 'center',
                                  mb: 1,
                                  '&:hover': {
                                    backgroundColor: 'rgba(0, 0, 0, 0.04)'
                                  },
                                  p: 0.5,
                                  borderRadius: 1,
                                  transition: 'background-color 0.2s'
                                }}
                                onClick={() => toggleAgentAnswerVisibility(step.id)}
                              >
                                <ExpandMoreIcon sx={{
                                  transform: isAgentAnswerVisible(step.id, step) ? 'rotate(180deg)' : 'rotate(0deg)',
                                  transition: 'transform 0.2s',
                                  fontSize: 20,
                                  mr: 0.5,
                                  color: theme.palette.info.main
                                }} />
                                <Typography variant="subtitle2" sx={{
                                  fontWeight: 600,
                                  color: theme.palette.info.main,
                                  textTransform: 'uppercase',
                                  fontSize: '0.75rem',
                                  letterSpacing: '0.5px'
                                }}>
                                  Agent Answer
                                </Typography>
                              </Box>
                              <Collapse in={isAgentAnswerVisible(step.id, step)}>
                                <Box sx={{
                                  pl: 3,
                                  '& p': { mb: 1 },
                                  '& p:last-child': { mb: 0 },
                                  '& ul, & ol': { pl: 2, mb: 1 },
                                  '& li': { mb: 0.5 },
                                  '& code': {
                                    backgroundColor: 'rgba(0, 0, 0, 0.1)',
                                    padding: '2px 4px',
                                    borderRadius: '4px',
                                    fontSize: '0.875em'
                                  },
                                  '& pre': {
                                    backgroundColor: 'rgba(0, 0, 0, 0.05)',
                                    p: 1,
                                    borderRadius: 1,
                                    overflow: 'auto'
                                  }
                                }}>
                                  <ReactMarkdown remarkPlugins={[remarkGfm]}>
                                    {step.agent_answer}
                                  </ReactMarkdown>
                                </Box>
                              </Collapse>
                            </Box>
                          )}

                          {/* Query Inspector Button for steps with query data */}
                          {hasQueryData(step) && (
                            <Box sx={{ mt: 2 }}>
                              <Button
                                size="small"
                                startIcon={<SearchIcon />}
                                onClick={() => handleOpenQueryInspector(step)}
                                variant="contained"
                                color="primary"
                                sx={{
                                  textTransform: 'none',
                                  fontWeight: 500,
                                  boxShadow: 1,
                                  '&:hover': {
                                    boxShadow: 2,
                                  },
                                }}
                              >
                                Inspect Query
                              </Button>
                            </Box>
                          )}
                        </Box>
                      </AccordionDetails>
                    )}
                  </Accordion>
                ))}

                {/* "Determining next step" indicator */}
                {planningSession.status === 'active' &&
                  planningSession.steps.length > 0 &&
                  planningSession.steps[planningSession.steps.length - 1].status === PlanningStepStatus.COMPLETED && (
                    <Accordion
                      disabled
                      sx={{
                        ...ACCORDION_BASE_STYLES,
                        opacity: 0.8,
                        backgroundColor: `${theme.palette.info.main}0D`, // 0D = 5% opacity in hex
                      }}
                    >
                      <AccordionSummary sx={ACCORDION_SUMMARY_STYLES}>
                        {renderAccordionContent(
                          <MoreHorizIcon sx={{ color: theme.palette.info.main, fontSize: 20 }} />,
                          `Step ${planningSession.steps.length + 1}: Determining next step...`,
                          undefined,
                          PlanningStepStatus.PENDING,
                          'pending'
                        )}
                      </AccordionSummary>
                    </Accordion>
                  )}
              </Box>
            )}

          </Collapse>
        </CardContent>
      </Card>

      {/* Query Inspector Modal */}
      {selectedQueryData && selectedQueryStep && (
        <QueryInspector
          open={queryInspectorOpen}
          onClose={handleCloseQueryInspector}
          queryType={getQueryType(selectedQueryStep)}
          queryData={selectedQueryData}
        />
      )}
    </Box>
  );
};

export default PlanningStepsCard;
