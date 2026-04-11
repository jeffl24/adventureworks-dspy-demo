import React, { useState, useEffect } from 'react';
import {
  Box,
  Typography,
  CircularProgress,
  Alert,
  Pagination,
  FormControl,
  InputLabel,
  Select,
  MenuItem,
  Card,
  CardContent,
} from '@mui/material';
import { SelectChangeEvent } from '@mui/material/Select';
import { fetchEventSource, EventSourceMessage } from '@microsoft/fetch-event-source';
import { reportService, ReportJob, GetUserJobsResponse } from '../../services/reportService';
import { getAuthorizedHeaders } from '../../utils/authUtils';
import { API_HOST } from '../../constants';
import JobStatus from './JobStatus';

interface JobListProps {
  refreshTrigger?: number;
}

const JobList = ({ refreshTrigger }: JobListProps) => {
  const [jobs, setJobs] = useState<ReportJob[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);

  useEffect(() => {
    loadJobs();
  }, [page, pageSize]);

  // Refresh jobs when refreshTrigger changes
  useEffect(() => {
    if (refreshTrigger && refreshTrigger > 0) {
      loadJobs();
    }
  }, [refreshTrigger]);

  // Set up SSE connection for real-time updates
  useEffect(() => {
    const controller = new AbortController();
    
    const setupSSE = async () => {
      try {
        const headers = await getAuthorizedHeaders();
        const sseUrl = `${API_HOST}/private/reports/jobs/stream`;
        
        await fetchEventSource(sseUrl, {
          signal: controller.signal,
          headers,
          openWhenHidden: true,
          async onopen() {
            console.log('SSE connection opened');
          },
          onmessage(event: EventSourceMessage) {
            if (!event.data || 
                typeof event.data !== 'string' || 
                event.data.length === 0 || 
                event.data.trim() === '') {
              return;
            }
            
            try {
              const data = JSON.parse(event.data);
              
              // Skip keepalive messages
              if (data.type === 'keepalive') {
                return;
              }
              
              if (data.type === 'job_update' && data.job) {
                const updatedJob: ReportJob = {
                  ...data.job,
                  created_at: data.job.created_at,
                  updated_at: data.job.completed_at || data.job.started_at || data.job.created_at,
                  started_at: data.job.started_at,
                  completed_at: data.job.completed_at,
                };

                setJobs(prevJobs => {
                  const jobIndex = prevJobs.findIndex(job => job.id === updatedJob.id);
                  if (jobIndex >= 0) {
                    // Update existing job
                    const newJobs = [...prevJobs];
                    newJobs[jobIndex] = updatedJob;
                    return newJobs;
                  } else {
                    // Job not in current view, might be on a different page
                    return prevJobs;
                  }
                });
              }
            } catch (err) {
              console.error('Error parsing SSE message:', err, 'Data:', event.data);
            }
          },
          onerror(error) {
            console.error('SSE connection error:', error);
          }
        });
      } catch (error) {
        console.error('Error setting up SSE connection:', error);
      }
    };

    setupSSE();

    // Cleanup on unmount
    return () => {
      controller.abort();
    };
  }, []); // Empty dependency array - only run once on mount

  const loadJobs = async () => {
    try {
      setLoading(true);
      setError(null);
      
      const response: GetUserJobsResponse = await reportService.getUserJobs(page, pageSize);
      
      setJobs(response.jobs);
      setTotal(response.total);
      setTotalPages(Math.ceil(response.total / pageSize));
    } catch (err) {
      setError('Failed to load jobs');
      console.error('Error loading jobs:', err);
    } finally {
      setLoading(false);
    }
  };

  const handlePageChange = (_event: React.ChangeEvent<unknown>, newPage: number) => {
    setPage(newPage);
  };

  const handlePageSizeChange = (event: SelectChangeEvent) => {
    setPageSize(parseInt(event.target.value));
    setPage(1); // Reset to first page when page size changes
  };


  const handleCancelJob = async (jobId: string) => {
    try {
      await reportService.cancelJob(jobId);
      
      // Update the job in the local state
      setJobs(prevJobs => 
        prevJobs.map(job => 
          job.id === jobId 
            ? { ...job, status: 'cancelled' as const }
            : job
        )
      );
    } catch (err) {
      console.error('Error cancelling job:', err);
      // Could add a toast notification here
    }
  };

  const handleDownloadReport = async (jobId: string) => {
    try {
      const blob = await reportService.downloadReport(jobId);
      
      // Create download link
      const url = window.URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      
      // Find the job to get the month for filename
      const job = jobs.find(j => j.id === jobId);
      const filename = job 
        ? `report-${job.month}.pdf`
        : `report-${jobId}.pdf`;
      
      link.download = filename;
      document.body.appendChild(link);
      link.click();
      
      // Cleanup
      window.URL.revokeObjectURL(url);
      document.body.removeChild(link);
    } catch (err) {
      console.error('Error downloading report:', err);
      // Could add a toast notification here
    }
  };

  if (loading && jobs.length === 0) {
    return (
      <Box sx={{ display: 'flex', justifyContent: 'center', py: 4 }}>
        <CircularProgress />
      </Box>
    );
  }

  return (
    <Box>
      <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 3 }}>
        <Typography variant="h4" component="h1">
          Report Jobs
        </Typography>
        
        <FormControl size="small" sx={{ minWidth: 120 }}>
          <InputLabel>Per Page</InputLabel>
          <Select
            value={pageSize.toString()}
            label="Per Page"
            onChange={handlePageSizeChange}
          >
            <MenuItem value="5">5</MenuItem>
            <MenuItem value="10">10</MenuItem>
            <MenuItem value="25">25</MenuItem>
            <MenuItem value="50">50</MenuItem>
          </Select>
        </FormControl>
      </Box>

      {error && (
        <Alert severity="error" sx={{ mb: 2 }}>
          {error}
        </Alert>
      )}

      {jobs.length === 0 && !loading ? (
        <Card>
          <CardContent>
            <Typography variant="body1" color="text.secondary" textAlign="center">
              No report jobs found. Generate your first report to get started.
            </Typography>
          </CardContent>
        </Card>
      ) : (
        <>
          {jobs.map((job) => (
            <JobStatus
              key={job.id}
              job={job}
              onCancel={handleCancelJob}
              onDownload={handleDownloadReport}
            />
          ))}

          {totalPages > 1 && (
            <Box sx={{ display: 'flex', justifyContent: 'center', mt: 3 }}>
              <Pagination
                count={totalPages}
                page={page}
                onChange={handlePageChange}
                color="primary"
                showFirstButton
                showLastButton
              />
            </Box>
          )}

          <Typography variant="body2" color="text.secondary" sx={{ mt: 2, textAlign: 'center' }}>
            Showing {Math.min((page - 1) * pageSize + 1, total)} to{' '}
            {Math.min(page * pageSize, total)} of {total} jobs
          </Typography>
        </>
      )}
    </Box>
  );
};

export default JobList;
