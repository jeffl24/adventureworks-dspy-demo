import { useState, useEffect } from 'react';
import {
  Box,
  Card,
  CardContent,
  Typography,
  FormControl,
  InputLabel,
  Select,
  MenuItem,
  Button,
  Alert,
  CircularProgress,
} from '@mui/material';
import { SelectChangeEvent } from '@mui/material/Select';
import { reportService } from '../../services/reportService';

interface ReportGeneratorProps {
  onReportQueued?: () => void;
}

const ReportGenerator = ({ onReportQueued }: ReportGeneratorProps) => {
  const [availableMonths, setAvailableMonths] = useState<string[]>([]);
  const [selectedMonth, setSelectedMonth] = useState<string>('');
  const [loading, setLoading] = useState(false);
  const [loadingMonths, setLoadingMonths] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  useEffect(() => {
    loadAvailableMonths();
  }, []);

  const loadAvailableMonths = async () => {
    try {
      setLoadingMonths(true);
      const response = await reportService.getAvailableMonths();
      setAvailableMonths(response.available_months);
      setError(null);
    } catch (err) {
      setError('Failed to load available months');
      console.error('Error loading available months:', err);
    } finally {
      setLoadingMonths(false);
    }
  };

  const handleMonthChange = (event: SelectChangeEvent) => {
    setSelectedMonth(event.target.value);
    setError(null);
    setSuccess(null);
  };

  const handleSubmit = async () => {
    if (!selectedMonth) {
      setError('Please select a month');
      return;
    }

    try {
      setLoading(true);
      setError(null);
      setSuccess(null);

      await reportService.queueReport({ month: selectedMonth });
      
      setSuccess(`Report for ${selectedMonth} has been queued successfully!`);
      setSelectedMonth('');
      
      // Notify parent component
      if (onReportQueued) {
        onReportQueued();
      }
    } catch (err) {
      setError('Failed to queue report. Please try again.');
      console.error('Error queueing report:', err);
    } finally {
      setLoading(false);
    }
  };

  const formatMonthDisplay = (month: string) => {
    // Convert YYYY-MM to more readable format
    const [year, monthNum] = month.split('-');
    const monthNames = [
      'January', 'February', 'March', 'April', 'May', 'June',
      'July', 'August', 'September', 'October', 'November', 'December'
    ];
    return `${monthNames[parseInt(monthNum) - 1]} ${year}`;
  };

  return (
    <Card>
      <CardContent>
        <Typography variant="h5" component="h2" gutterBottom>
          Generate Monthly Report
        </Typography>
        
        <Typography variant="body2" color="text.secondary" paragraph>
          Select a month to generate a comprehensive sensor data report. Only months with sufficient trailing data are available for selection.
        </Typography>

        {error && (
          <Alert severity="error" sx={{ mb: 2 }}>
            {error}
          </Alert>
        )}

        {success && (
          <Alert severity="success" sx={{ mb: 2 }}>
            {success}
          </Alert>
        )}

        <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
          <FormControl fullWidth disabled={loadingMonths || loading}>
            <InputLabel id="month-select-label">Select Month</InputLabel>
            <Select
              labelId="month-select-label"
              id="month-select"
              value={selectedMonth}
              label="Select Month"
              onChange={handleMonthChange}
            >
              {loadingMonths ? (
                <MenuItem disabled>
                  <CircularProgress size={20} sx={{ mr: 1 }} />
                  Loading available months...
                </MenuItem>
              ) : availableMonths.length === 0 ? (
                <MenuItem disabled>No months available</MenuItem>
              ) : (
                availableMonths.map((month) => (
                  <MenuItem key={month} value={month}>
                    {formatMonthDisplay(month)}
                  </MenuItem>
                ))
              )}
            </Select>
          </FormControl>

          <Button
            variant="contained"
            onClick={handleSubmit}
            disabled={!selectedMonth || loading || loadingMonths}
            sx={{ alignSelf: 'flex-start' }}
          >
            {loading ? (
              <>
                <CircularProgress size={20} sx={{ mr: 1 }} />
                Queueing Report...
              </>
            ) : (
              'Generate Report'
            )}
          </Button>
        </Box>
      </CardContent>
    </Card>
  );
};

export default ReportGenerator;
