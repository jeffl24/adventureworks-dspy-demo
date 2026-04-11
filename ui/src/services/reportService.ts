import { fetchData } from './apiService';
import { getAuthorizedHeaders } from '../utils/authUtils';
import { API_HOST } from '../constants';

// Types based on the backend API models
export interface ReportJob {
  id: string;
  user_id: string;
  month: string;
  status: 'queued' | 'processing' | 'completed' | 'failed' | 'cancelled';
  progress_percent: number;
  error_message?: string;
  s3_key?: string;
  config_used: string;
  created_at: string;
  updated_at: string;
}

export interface QueueReportRequest {
  month: string;
}

export interface GetUserJobsResponse {
  jobs: ReportJob[];
  total: number;
  page: number;
  page_size: number;
}

export interface AvailableMonthsResponse {
  available_months: string[];
}

export interface JobStatusSummaryResponse {
  queued: number;
  processing: number;
  completed: number;
  failed: number;
  cancelled: number;
}

class ReportService {
  async queueReport(request: QueueReportRequest): Promise<ReportJob> {
    const headers = await getAuthorizedHeaders();
    const requestBody = {
      month: request.month,
      config_used: 'default', // Backend expects this field
    };
    return fetchData<ReportJob>(`${API_HOST}/private/reports/queue`, {
      method: 'POST',
      headers,
      body: requestBody,
    });
  }

  async getUserJobs(page: number = 1, pageSize: number = 10): Promise<GetUserJobsResponse> {
    const headers = await getAuthorizedHeaders();
    const skip = (page - 1) * pageSize;
    const response = await fetchData<any>(
      `${API_HOST}/private/reports/jobs?skip=${skip}&limit=${pageSize}`,
      { headers }
    );
    
    // Transform backend response to match frontend expectations
    const transformedJobs = response.jobs.map((job: any) => ({
      ...job,
      // Use the most recent timestamp as updated_at
      updated_at: job.completed_at || job.started_at || job.created_at,
    }));

    return {
      jobs: transformedJobs,
      total: response.total_count,
      page: response.current_page,
      page_size: response.page_size,
    };
  }

  async getJobDetails(jobId: string): Promise<ReportJob> {
    const headers = await getAuthorizedHeaders();
    return fetchData<ReportJob>(`${API_HOST}/private/reports/jobs/${jobId}`, { headers });
  }

  async getAvailableMonths(): Promise<AvailableMonthsResponse> {
    const headers = await getAuthorizedHeaders();
    return fetchData<AvailableMonthsResponse>(`${API_HOST}/private/reports/available-months`, { headers });
  }

  async downloadReport(jobId: string): Promise<Blob> {
    const headers = await getAuthorizedHeaders();
    
    const response = await fetch(`${API_HOST}/private/reports/jobs/${jobId}/download`, {
      headers,
    });

    if (!response.ok) {
      throw new Error(`Failed to download report: ${response.status}`);
    }

    return response.blob();
  }

  async cancelJob(jobId: string): Promise<ReportJob> {
    const headers = await getAuthorizedHeaders();
    return fetchData<ReportJob>(`${API_HOST}/private/reports/jobs/${jobId}/cancel`, {
      method: 'DELETE',
      headers,
    });
  }

  async getJobStatusSummary(): Promise<JobStatusSummaryResponse> {
    const headers = await getAuthorizedHeaders();
    return fetchData<JobStatusSummaryResponse>(`${API_HOST}/private/reports/status-summary`, { headers });
  }
}

export const reportService = new ReportService();
