import Switch, { SwitchProps } from "@mui/material/Switch";
import { styled } from "@mui/material/styles";
import MuiAppBar, { AppBarProps as MuiAppBarProps } from "@mui/material/AppBar";
import { SIDEBAR_WIDTH_PIXELS } from "../../constants";
import { forwardRef, ReactNode } from "react";

interface AppBarProps extends MuiAppBarProps {
  open?: boolean;
  drawerWidth?: number;
}

interface CustomSwitchProps extends SwitchProps {
  thumbIconChecked: ReactNode;
  thumbIconUnchecked: ReactNode;
  trackColorChecked?: string;
  trackColorUnchecked?: string;
  thumbColorChecked?: string;
  thumbColorUnchecked?: string;
}

export const AppBar = styled(MuiAppBar, {
  shouldForwardProp: (prop) => prop !== "open" && prop !== "drawerWidth",
})<AppBarProps>(({ theme, drawerWidth = SIDEBAR_WIDTH_PIXELS }) => ({
  transition: theme.transitions.create(["margin-left", "width"], {
    easing: theme.transitions.easing.sharp,
    duration: theme.transitions.duration.leavingScreen,
  }),
  variants: [
    {
      props: ({ open }) => open,
      style: {
        width: `calc(100% - ${drawerWidth}px)`,
        marginLeft: `${drawerWidth}px`,
        transition: theme.transitions.create(["margin-left", "width"], {
          easing: theme.transitions.easing.easeOut,
          duration: theme.transitions.duration.enteringScreen,
        }),
      },
    },
  ],
}));

export const MaterialUISwitch = styled(Switch)(({ theme }) => ({
  width: 46,
  height: 26,
  padding: 5,
  "& .MuiSwitch-switchBase": {
    margin: 1,
    padding: 0,
    transform: "translateX(3px)",
    "&.Mui-checked": {
      color: theme.palette.header.icon,
      transform: "translateX(18px)",
      "& .MuiSwitch-thumb": {
        // Dark thumb for dark mode (checked)
        backgroundColor: theme.palette.header.icon,
      },
      "& .MuiSwitch-thumb:before": {
        // Moon icon - use header primary color
        backgroundImage: `url('data:image/svg+xml;utf8,<svg xmlns="http://www.w3.org/2000/svg" height="20" width="20" viewBox="0 0 20 20"><path fill="${encodeURIComponent(
          theme.palette.primary.main,
        )}" d="M4.2 2.5l-.7 1.8-1.8.7 1.8.7.7 1.8.6-1.8L6.7 5l-1.9-.7-.6-1.8zm15 8.3a6.7 6.7 0 11-6.6-6.6 5.8 5.8 0 006.6 6.6z"/></svg>')`,
      },
      "& + .MuiSwitch-track": {
        opacity: 0.95,
        backgroundColor: theme.palette.header.accent,
      },
    },
  },
  "& .MuiSwitch-thumb": {
    // Light thumb for light mode (unchecked)
    backgroundColor: theme.palette.header.icon,
    width: 24,
    height: 24,
    "&::before": {
      content: "''",
      position: "absolute",
      width: "100%",
      height: "100%",
      left: 0,
      top: 0,
      backgroundRepeat: "no-repeat",
      backgroundPosition: "center",
      // Sun icon - dark color for good contrast against light thumb
      backgroundImage: `url('data:image/svg+xml;utf8,<svg xmlns="http://www.w3.org/2000/svg" height="20" width="20" viewBox="0 0 20 20"><path fill="${encodeURIComponent(
        theme.palette.primary.main,
      )}" d="M9.305 1.667V3.75h1.389V1.667h-1.39zm-4.707 1.95l-.982.982L5.09 6.072l.982-.982-1.473-1.473zm10.802 0L13.927 5.09l.982.982 1.473-1.473-.982-.982zM10 5.139a4.872 4.872 0 00-4.862 4.86A4.872 4.872 0 0010 14.862 4.872 4.872 0 0014.86 10 4.872 4.872 0 0010 5.139zm0 1.389A3.462 3.462 0 0113.471 10a3.462 3.462 0 01-3.473 3.472A3.462 3.462 0 016.527 10 3.462 3.462 0 0110 6.528zM1.665 9.305v1.39h2.083v-1.39H1.666zm14.583 0v1.39h2.084v-1.39h-2.084zM5.09 13.928L3.616 15.4l.982.982 1.473-1.473-.982-.982zm9.82 0l-.982.982 1.473 1.473.982-.982-1.473-1.473zM9.305 16.25v2.083h1.389V16.25h-1.39z"/></svg>')`,
    },
  },
  "& .MuiSwitch-track": {
    opacity: 0.6,
    backgroundColor: theme.palette.header.accent,
    borderRadius: 20 / 2,
  },
}));

export const CustomSwitch = styled(
  forwardRef<HTMLButtonElement, CustomSwitchProps>((
    { 
      thumbIconChecked, 
      thumbIconUnchecked, 
      trackColorChecked, 
      trackColorUnchecked, 
      thumbColorChecked, 
      thumbColorUnchecked, 
      ...props 
    }, ref) => (
      <Switch
        focusVisibleClassName=".Mui-focusVisible"
        disableRipple
        {...props} // Pass only valid SwitchProps to the underlying Switch component
        ref={ref} // Forward the ref to the Switch component
        icon={<span className="MuiSwitch-thumb">{thumbIconUnchecked}</span>}
        checkedIcon={<span className="MuiSwitch-thumb">{thumbIconChecked}</span>}
      />
    )
  )
)<CustomSwitchProps>(
  ({
    trackColorChecked,
    trackColorUnchecked,
    thumbColorChecked,
    thumbColorUnchecked,
  }) => ({
    width: 46,
    height: 26,
    padding: 5,
    "& .MuiSwitch-switchBase": {
      margin: 1,
      padding: 0,
      transform: "translateX(3px)",
      "&.Mui-checked": {
        color: "#fff",
        transform: "translateX(18px)",
        "& .MuiSwitch-thumb": {
          backgroundColor: thumbColorChecked || "#003892",
        },
        "& + .MuiSwitch-track": {
          opacity: 1,
          backgroundColor: trackColorChecked || "#aab4be",
        },
      },
      "&:not(.Mui-checked)": {
        "& .MuiSwitch-thumb": {
          backgroundColor: thumbColorUnchecked || "#001e3c",
        },
        "& + .MuiSwitch-track": {
          opacity: 1,
          backgroundColor: trackColorUnchecked || "#aab4be",
        },
      },
    },
    "& .MuiSwitch-thumb": {
      width: 24,
      height: 24,
      borderRadius: "50%",
      display: "flex",
      alignItems: "center",
      justifyContent: "center",
      "& svg": {
        fontSize: 16,
      },
    },
    "& .MuiSwitch-track": {
      opacity: 1,
      backgroundColor: trackColorUnchecked || "#aab4be",
      borderRadius: 20 / 2,
    },
  })
);
