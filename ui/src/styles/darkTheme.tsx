import { createTheme } from '@mui/material/styles';
import '../types/theme';

const darkTheme = createTheme({
  palette: {
    primary: {
      main: '#71b2f5', // Bright blue for good contrast against dark background
    },
    secondary: {
      main: '#495057',
    },
    info: {
      main: '#4fc3f7', // Lighter blue for info/accent
    },
    background: {
      default: "#343A40",
      paper: "#202020"
    },
    text: {
      primary: '#FFFFFF',
      secondary: '#757575',
    },
    action: {
      active: '#FFF',
      hover: "#2A2A2A",
      selected: "#2A2A2A"
    },
    // Header-specific colors for better contrast on light header background
    header: {
      text: '#000000',      // Dark text for light header background
      icon: '#333333',      // Dark icons for light header background
      accent: '#F5F5F5',    // Light accent color for hover states
    },
  },
  components: {
    MuiTypography: {
      styleOverrides: {
        root: {
          '& a': {
            // The specific color for anchor elements
            color: '#71b2f5', 
          },
        },
      },
    }
  }
});

export default darkTheme;
