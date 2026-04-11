import { Box, styled } from "@mui/material";
import { SIDEBAR_WIDTH_PIXELS } from "../../constants";

export const Main = styled(Box, {
  shouldForwardProp: (prop) =>
    prop !== "open" && prop !== "drawerWidth" && prop !== "mainWidth",
})<{
  open?: boolean; // Prop for sidebar open state
  drawerWidth?: number; // Prop for the width of the drawer
  mainWidth?: number; // Prop for the width of the Main component as percentage
}>(({ theme, open, drawerWidth = SIDEBAR_WIDTH_PIXELS }) => ({
  flexGrow: 1,
  transition: theme.transitions.create(["margin-left", "width"], {
    easing: open
      ? theme.transitions.easing.easeOut
      : theme.transitions.easing.sharp,
    duration: open
      ? theme.transitions.duration.enteringScreen
      : theme.transitions.duration.leavingScreen,
  }),
  marginLeft: open ? `${drawerWidth}px` : 0,
  marginRight: 0,
}));