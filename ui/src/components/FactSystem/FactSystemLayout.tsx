import React, { useState } from 'react';
import {
  Box,
  Card,
  CardContent,
  Typography,
  Tabs,
  Tab,
  useTheme,
} from '@mui/material';
import {
  Psychology as FactIcon,
  Queue as QueueIcon,
} from '@mui/icons-material';
import FactList from './FactList';
import FactLearningQueue from './FactLearningQueue';

interface TabPanelProps {
  children?: React.ReactNode;
  index: number;
  value: number;
}

const TabPanel: React.FC<TabPanelProps> = ({ children, value, index }) => {
  return (
    <div role="tabpanel" hidden={value !== index}>
      {value === index && <Box>{children}</Box>}
    </div>
  );
};

const FactSystemLayout: React.FC = () => {
  const theme = useTheme();
  const [activeTab, setActiveTab] = useState(0);

  const handleTabChange = (_event: React.SyntheticEvent, newValue: number) => {
    setActiveTab(newValue);
  };

  return (
    <Box 
      sx={{ 
        minHeight: 'calc(100vh - 64px)', // Account for header height
        display: 'flex',
        flexDirection: 'column',
        maxWidth: 1200, 
        mx: 'auto', 
        p: 3 
      }}
    >
      {/* Header */}
      <Box sx={{ display: 'flex', alignItems: 'center', gap: 2, mb: 3, flexShrink: 0 }}>
        <FactIcon sx={{ color: theme.palette.primary.main, fontSize: 32 }} />
        <Typography variant="h4" sx={{ fontWeight: 600, color: theme.palette.primary.main }}>
          Fact System Administration
        </Typography>
      </Box>

      {/* Navigation Tabs */}
      <Card elevation={2} sx={{ mb: 3, flexShrink: 0 }}>
        <CardContent sx={{ p: 0 }}>
          <Tabs
            value={activeTab}
            onChange={handleTabChange}
            sx={{
              borderBottom: 1,
              borderColor: 'divider',
              '& .MuiTab-root': {
                textTransform: 'none',
                fontWeight: 500,
                fontSize: '1rem',
                minHeight: 64,
              },
            }}
          >
            <Tab
              icon={<FactIcon />}
              iconPosition="start"
              label="Fact Management"
              sx={{ px: 3 }}
            />
            <Tab
              icon={<QueueIcon />}
              iconPosition="start"
              label="Learning Queue"
              sx={{ px: 3 }}
            />
          </Tabs>
        </CardContent>
      </Card>

      {/* Tab Content - Scrollable */}
      <Box sx={{ flexGrow: 1 }}>
        <TabPanel value={activeTab} index={0}>
          <FactList />
        </TabPanel>
        <TabPanel value={activeTab} index={1}>
          <FactLearningQueue />
        </TabPanel>
      </Box>
    </Box>
  );
};

export default FactSystemLayout;
