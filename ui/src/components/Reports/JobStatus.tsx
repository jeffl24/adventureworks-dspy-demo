import {
  Box,
  Card,
  CardContent,
  Typography,
  LinearProgress,
  Chip,
  IconButton,
  Button,
  Tooltip,
} from '@mui/material';
import {
  Download as DownloadIcon,
  Cancel as CancelIcon,
  Error as ErrorIcon,
  CheckCircle as CheckCircleIcon,
  Schedule as ScheduleIcon,
  PlayArrow as PlayArrowIcon,
} from '@mui/icons-material';
import { ReportJob } from '../../services/reportService';
import { formatDateTimeCompact, isValidDateString } from '../../utils/dateUtils';

interface JobStatusProps {
  job: ReportJob;
  onCancel?: (jobId: string) => void;
  onDownload?: (jobId: string) => void;
  showActions?: boolean;
}

const JobStatus = ({ 
  job, 
  onCancel, 
  onDownload, 
  showActions = true 
}: JobStatusProps) => {
  const formatMonthDisplay = (month: string) => {
    const [year, monthNum] = month.split('-');
    const monthNames = [
      'January', 'February', 'March', 'April', 'May', 'June',
      'July', 'August', 'September', 'October', 'November', 'December'
    ];
    return `${monthNames[parseInt(monthNum) - 1]} ${year}`;
  };


  const getStatusIcon = (status: string) => {
    switch (status) {
      case 'queued':
        return <ScheduleIcon />;
      case 'processing':
        return <PlayArrowIcon />;
      case 'completed':
        return <CheckCircleIcon />;
      case 'failed':
        return <ErrorIcon />;
      case 'cancelled':
        return <CancelIcon />;
      default:
        return <ScheduleIcon />;
    }
  };

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'queued':
        return 'default';
      case 'processing':
        return 'primary';
      case 'completed':
        return 'success';
      case 'failed':
        return 'error';
      case 'cancelled':
        return 'warning';
      default:
        return 'default';
    }
  };

  const canCancel = job.status === 'queued' || job.status === 'processing';
  const canDownload = job.status === 'completed';

  const handleCancel = () => {
    if (onCancel && canCancel) {
      onCancel(job.id);
    }
  };

  const handleDownload = () => {
    if (onDownload && canDownload) {
      onDownload(job.id);
    }
  };

  return (
    <Card sx={{ mb: 2 }}>
      <CardContent>
        <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', mb: 2 }}>
          <Box>
            <Typography variant="h6" component="h3">
              {formatMonthDisplay(job.month)} Report
            </Typography>
            {isValidDateString(job.created_at) && (
              <Typography variant="body2" color="text.secondary">
                Created: {formatDateTimeCompact(job.created_at)}
              </Typography>
            )}
            {job.updated_at !== job.created_at && isValidDateString(job.updated_at) && (
              <Typography variant="body2" color="text.secondary">
                Updated: {formatDateTimeCompact(job.updated_at)}
              </Typography>
            )}
          </Box>
          
          <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
            <Chip
              icon={getStatusIcon(job.status)}
              label={job.status.charAt(0).toUpperCase() + job.status.slice(1)}
              color={getStatusColor(job.status) as any}
              variant="outlined"
            />
            
            {showActions && (
              <Box sx={{ display: 'flex', gap: 1 }}>
                {canDownload && (
                  <Tooltip title="Download Report">
                    <Button
                      variant="contained"
                      size="small"
                      startIcon={<DownloadIcon />}
                      onClick={handleDownload}
                    >
                      Download
                    </Button>
                  </Tooltip>
                )}
                
                {canCancel && (
                  <Tooltip title="Cancel Job">
                    <IconButton
                      color="error"
                      size="small"
                      onClick={handleCancel}
                    >
                      <CancelIcon />
                    </IconButton>
                  </Tooltip>
                )}
              </Box>
            )}
          </Box>
        </Box>

        {/* Progress Bar for processing jobs */}
        {job.status === 'processing' && (
          <Box sx={{ mb: 2 }}>
            <Box sx={{ display: 'flex', justifyContent: 'space-between', mb: 1 }}>
              <Typography variant="body2">Progress</Typography>
              <Typography variant="body2">{job.progress_percent}%</Typography>
            </Box>
            <LinearProgress 
              variant="determinate" 
              value={job.progress_percent} 
              sx={{ height: 8, borderRadius: 4 }}
            />
          </Box>
        )}

        {/* Error message for failed jobs */}
        {job.status === 'failed' && job.error_message && (
          <Box sx={{ mt: 1 }}>
            <Typography variant="body2" color="error">
              Error: {job.error_message}
            </Typography>
          </Box>
        )}

        {/* Job ID for reference */}
        <Typography variant="caption" color="text.secondary">
          Job ID: {job.id}
        </Typography>
      </CardContent>
    </Card>
  );
};

export default JobStatus;
