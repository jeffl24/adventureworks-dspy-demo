// Knowledge citation details from RAG system
export interface KnowledgeCitation {
  index: number;           // [1], [2], etc.
  document_title: string;
  filename: string;
  file_type: string;
  page_number?: number;
  section_title?: string;
  chunk_excerpt: string;   // Preview text
  similarity: number;      // Relevance score (0-1)
  chunk_id: number;
  document_id: number;
}

export interface Source {
  source: string;
  Keywords?: string[];
  PlanName?: string[];
  CoverageYear?: string;
  page_number?: number;
  // Knowledge system extensions
  type?: 'database' | 'knowledge';  // Source type identifier
  citation?: KnowledgeCitation;     // Knowledge citation details
}

export enum MessageType {
  USER,
  RESPONSE,
};

export enum PlanningStepStatus {
  PENDING = 'pending',
  IN_PROGRESS = 'in_progress',
  COMPLETED = 'completed',
  ERROR = 'error'
}

export interface PlanningStep {
  id: string;
  agent_name: string;
  agent_description: string;
  selection_reasoning?: string;
  status: PlanningStepStatus;
  step_number: number;
  results_summary?: string;
  detailed_results?: any;
  agent_answer?: string;
  error?: string;
  timestamp: number;
}

export interface PlanningSession {
  session_id: string;
  original_query: string;
  current_query?: string;
  max_turns: number;
  steps: PlanningStep[];
  status: 'active' | 'completed' | 'error' | 'needs_clarification';
  start_time: number;
  end_time?: number;
  needs_user_input?: boolean;
}

export interface Message {
  message: string;
  type: MessageType;
  index: number;
  sources?: Source[];
  message_tokens?: string;
  input?: string;
  context?: any[];
  chat_history?: any[];
  queries?: string[];
  requests?: string[];
  status_message?: string;
  planning_session?: PlanningSession;
}

export * from './theme';
