import { MenuItem, styled } from "@mui/material";

export const CustomMenuItem = styled(MenuItem)(({ theme }) => ({
  borderRadius: theme.shape.borderRadius,
  margin: theme.spacing(0, 1),
  padding: theme.spacing(1, 2),
  '&:hover': {
    backgroundColor: theme.palette.primary.light, // Highlight color
  },
}));