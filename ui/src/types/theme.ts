import '@mui/material/styles';

declare module '@mui/material/styles' {
  interface Palette {
    header: {
      text: string;
      icon: string;
      accent: string;
    };
  }

  interface PaletteOptions {
    header?: {
      text?: string;
      icon?: string;
      accent?: string;
    };
  }
}
