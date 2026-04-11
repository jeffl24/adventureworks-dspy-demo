import { Chip, styled } from "@mui/material";

export const StyledChip = styled(Chip, {
  shouldForwardProp: (prop) => prop !== "selected",
})<{ selected: boolean }>(({ theme, selected }) => ({
  cursor: "pointer",
  borderColor: theme.palette.secondary.main,
  backgroundColor: selected ? theme.palette.secondary.main : "transparent",
  ".MuiChip-icon": {
    color: theme.palette.text.primary,
  },
}));
