import { createTheme } from '@mui/material/styles';
import '../types/theme';

const lightTheme = createTheme({
  palette: {
    primary: {
      main: '#3873b0', // Dark blue for good contrast against light background
    },
    secondary: {
      main: '#CCC',
    },
    info: {
      main: '#1976d2', // Darker blue for info/accent
    },
    background: {
      default: "#ECECEC",
      paper: "#DDDDDD"
    },
    text: {
      primary: '#202020',
      secondary: '#000',
    },
    action: {
      active: '#202020',
      hover: "#CCC",
      selected: "#CCC"
    },
    // Header-specific colors for better contrast on dark header background
    header: {
      text: '#FFFFFF',      // Light text for dark header background
      icon: '#FFFFFF',      // Light icons for dark header background
      accent: '#E3F2FD',    // Light accent color for hover states
    },
  },
  components: {
    MuiTypography: {
      styleOverrides: {
        root: {
          '& a': {
            // The specific color for anchor elements
            color: '#3873b0', 
          },
        },
      },
    }
  }
});

export default lightTheme;
