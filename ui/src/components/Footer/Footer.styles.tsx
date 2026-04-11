import { Box, styled } from "@mui/material";
import { SIDEBAR_WIDTH_PIXELS } from "../../constants";

export const StyledFooter = styled(Box, {
  shouldForwardProp: (prop) => prop !== "open" && prop !== "drawerWidth",
})<{
  open?: boolean; // Prop for sidebar open state
  drawerWidth?: number; // Prop for the width of the drawer
}>(({ theme, open, drawerWidth = SIDEBAR_WIDTH_PIXELS }) => ({
  transition: theme.transitions.create(["margin-left", "width"], {
    easing: open
      ? theme.transitions.easing.easeOut
      : theme.transitions.easing.sharp,
    duration: open
      ? theme.transitions.duration.enteringScreen
      : theme.transitions.duration.leavingScreen,
  }),
  width: `calc(100% - ${open ? drawerWidth : 0}px)`,
  marginLeft: open ? `${drawerWidth}px` : 0,
  position: "fixed",
  bottom: 0,
  display: "flex",
  justifyContent: "center",
  alignItems: "center",
  height: "30px",
}));
