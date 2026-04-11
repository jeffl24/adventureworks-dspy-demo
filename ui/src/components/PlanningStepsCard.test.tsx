import React from 'react';
import { render, screen } from '@testing-library/react';
import { ThemeProvider } from '@mui/material/styles';
import { createTheme } from '@mui/material/styles';
import PlanningStepsCard from './PlanningStepsCard';
import { PlanningSession, PlanningStepStatus } from '../types';

const theme = createTheme();

const mockPlanningSession: PlanningSession = {
  session_id: 'test-session-123',
  original_query: 'What is the capital of France?',
  max_turns: 5,
  status: 'active',
  start_time: Date.now(),
  steps: [
    {
      id: 'fact-1-123',
      agent_name: 'fact',
      agent_description: 'Looking up relevant facts...',
      selection_reasoning: 'User is asking for factual information',
      status: PlanningStepStatus.COMPLETED,
      step_number: 1,
      results_summary: 'Found relevant facts about France',
      detailed_results: { capital: 'Paris', population: '67 million' },
      timestamp: Date.now() - 5000,
    },
    {
      id: 'final_answer-2-124',
      agent_name: 'final_answer',
      agent_description: 'Writing an answer...',
      selection_reasoning: 'Ready to provide final answer',
      status: PlanningStepStatus.IN_PROGRESS,
      step_number: 2,
      timestamp: Date.now() - 1000,
    },
  ],
};

const TestWrapper: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <ThemeProvider theme={theme}>
    {children}
  </ThemeProvider>
);

describe('PlanningStepsCard', () => {
  it('renders planning session with steps', () => {
    render(
      <TestWrapper>
        <PlanningStepsCard planningSession={mockPlanningSession} />
      </TestWrapper>
    );

    // Check if the main heading is present
    expect(screen.getByText('🤔 Analyzing your question...')).toBeInTheDocument();
    
    // Check if the original query is displayed
    expect(screen.getByText('What is the capital of France?')).toBeInTheDocument();
    
    // Check if steps are displayed
    expect(screen.getByText('Step 1: Looking up relevant facts...')).toBeInTheDocument();
    expect(screen.getByText('Step 2: Writing an answer...')).toBeInTheDocument();
    
    // Check if results summary is displayed
    expect(screen.getByText('Found relevant facts about France')).toBeInTheDocument();
    
    // Check if progress is shown
    expect(screen.getByText('1/2 steps')).toBeInTheDocument();
  });

  it('shows completed status when planning is done', () => {
    const completedSession: PlanningSession = {
      ...mockPlanningSession,
      status: 'completed',
      end_time: Date.now(),
      steps: mockPlanningSession.steps.map(step => ({
        ...step,
        status: PlanningStepStatus.COMPLETED,
      })),
    };

    render(
      <TestWrapper>
        <PlanningStepsCard planningSession={completedSession} />
      </TestWrapper>
    );

    expect(screen.getByText('✅ Analysis complete')).toBeInTheDocument();
  });

  it('handles error status', () => {
    const errorSession: PlanningSession = {
      ...mockPlanningSession,
      status: 'error',
    };

    render(
      <TestWrapper>
        <PlanningStepsCard planningSession={errorSession} />
      </TestWrapper>
    );

    expect(screen.getByText('❌ Analysis encountered an error')).toBeInTheDocument();
  });

  it('shows "Determining next step" indicator when appropriate', () => {
    // Create a session where the last step is completed and session is still active
    const sessionWithCompletedLastStep: PlanningSession = {
      ...mockPlanningSession,
      status: 'active',
      steps: [
        {
          id: 'fact-1-123',
          agent_name: 'fact',
          agent_description: 'Looking up relevant facts...',
          selection_reasoning: 'User is asking for factual information',
          status: PlanningStepStatus.COMPLETED, // Last step is completed
          step_number: 1,
          results_summary: 'Found relevant facts about France',
          detailed_results: { capital: 'Paris', population: '67 million' },
          timestamp: Date.now() - 5000,
        }
      ],
    };

    render(
      <TestWrapper>
        <PlanningStepsCard planningSession={sessionWithCompletedLastStep} />
      </TestWrapper>
    );

    // Check if the "Determining next step" indicator is displayed
    expect(screen.getByText('Step 2: Determining next step...')).toBeInTheDocument();
  });

  it('does not show "Determining next step" indicator when last step is in progress', () => {
    // The default mockPlanningSession has the last step in progress
    render(
      <TestWrapper>
        <PlanningStepsCard planningSession={mockPlanningSession} />
      </TestWrapper>
    );

    // Check that the "Determining next step" indicator is not displayed
    expect(screen.queryByText('Step 3: Determining next step...')).not.toBeInTheDocument();
  });

  it('does not show "Determining next step" indicator when planning is completed', () => {
    const completedSession: PlanningSession = {
      ...mockPlanningSession,
      status: 'completed',
      end_time: Date.now(),
      steps: mockPlanningSession.steps.map(step => ({
        ...step,
        status: PlanningStepStatus.COMPLETED,
      })),
    };

    render(
      <TestWrapper>
        <PlanningStepsCard planningSession={completedSession} />
      </TestWrapper>
    );

    // Check that the "Determining next step" indicator is not displayed
    expect(screen.queryByText('Step 3: Determining next step...')).not.toBeInTheDocument();
  });
});
