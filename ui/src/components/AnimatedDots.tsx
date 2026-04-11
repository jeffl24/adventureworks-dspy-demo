import { Box } from '@mui/material';
import { keyframes } from '@emotion/react';

// Keyframes for the bouncing animation
const bounce = keyframes`
  0%, 100% {
    transform: scale(1);
  }
  50% {
    transform: scale(1.5);
  }
`;

const AnimatedDots = () => {
  return (
    <Box sx={{ display: 'flex', justifyContent: 'center', alignItems: 'center' }}>
      <Box
        sx={{
          width: 10,
          height: 10,
          bgcolor: 'secondary.main',
          borderRadius: '50%',
          animation: `${bounce} 1s infinite ease-in-out`,
          animationDelay: '0s',
          marginX: 0.5,
        }}
      />
      <Box
        sx={{
          width: 10,
          height: 10,
          bgcolor: 'secondary.main',
          borderRadius: '50%',
          animation: `${bounce} 1s infinite ease-in-out`,
          animationDelay: '0.2s',
          marginX: 0.5,
        }}
      />
      <Box
        sx={{
          width: 10,
          height: 10,
          bgcolor: 'secondary.main',
          borderRadius: '50%',
          animation: `${bounce} 1s infinite ease-in-out`,
          animationDelay: '0.4s',
          marginX: 0.5,
        }}
      />
    </Box>
  );
};

export default AnimatedDots;