export interface AtomicFact {
  id: number;
  fact_text: string;
  source?: string;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface FactLearningQueueItem {
  id: number;
  fact_text: string;
  source_session_id?: string;
  source_context?: string;
  status: 'pending' | 'approved' | 'rejected';
  reviewed_by?: string;
  review_notes?: string;
  created_at: string;
  reviewed_at?: string;
}

export interface FactFormData {
  fact_text: string;
}

export interface QueueReviewData {
  action: 'approve' | 'reject' | 'edit_and_approve';
  review_notes?: string;
  edited_fact_text?: string;
}
