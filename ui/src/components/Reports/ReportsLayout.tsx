import { useState } from 'react';
import { Box, Container } from '@mui/material';
import ReportGenerator from './ReportGenerator';
import JobList from './JobList';

const ReportsLayout = () => {
  const [refreshTrigger, setRefreshTrigger] = useState(0);

  const handleReportQueued = () => {
    // Trigger a refresh of the job list by incrementing the counter
    setRefreshTrigger(prev => prev + 1);
  };

  return (
    <Container maxWidth="lg" sx={{ py: 2, height: '100%', overflow: 'auto' }}>
      <Box sx={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
        <ReportGenerator onReportQueued={handleReportQueued} />
        <JobList refreshTrigger={refreshTrigger} />
      </Box>
    </Container>
  );
};

export default ReportsLayout;
