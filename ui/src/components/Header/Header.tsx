import { Toolbar, Typography, Box, IconButton, Tooltip, Button } from "@mui/material";
import AccountMenu from "../AccountMenu/AccountMenu";
import NotificationsMenu from "../NotificationsMenu";
import ViewSidebarRoundedIcon from '@mui/icons-material/ViewSidebarRounded';
import AddRoundedIcon from '@mui/icons-material/AddRounded';
import AssessmentIcon from '@mui/icons-material/Assessment';
import { AppBar, MaterialUISwitch, CustomSwitch } from "./Header.styles";
import { useDispatch, useSelector } from "react-redux";
import { AppDispatch, RootState } from "../../store";
import { setDarkMode, setVerboseOutput } from "../../redux/slices/localSettingsSlice";
import DensityLargeIcon from '@mui/icons-material/DensityLarge';
import FormatAlignJustifyIcon from '@mui/icons-material/FormatAlignJustify';
import { useNavigate } from "react-router-dom";


interface HeaderInputProps {
  open: boolean;
  onToggleSidebar: () => void;
  onNewSession: () => void;
}

const Header: React.FC<HeaderInputProps> = ({
  open,
  onToggleSidebar,
  onNewSession,
}) => {
  const { darkMode, verbose_output } = useSelector((state: RootState) => state.localSettings);
  const dispatch: AppDispatch = useDispatch();
  const navigate = useNavigate();

  const handleDisplaySwitchToggle = (event: React.ChangeEvent<HTMLInputElement>) => {
    dispatch(setDarkMode(event.target.checked));
  };

  const handleVerboseSwitchToggle = (event: React.ChangeEvent<HTMLInputElement>) => {
    dispatch(setVerboseOutput(event.target.checked))
  };

  return (
    <AppBar position="fixed" open={open} elevation={0}>
      <Toolbar>
        {!open && (
          <>
            {/* Toggle Sidebar Button */}
            <Tooltip title={"Open sidebar"}>
              <IconButton
                edge="start"
                aria-label="menu"
                size="small"
                sx={{
                  borderRadius: "4px",
                  marginRight: "10px",
                  transform: "rotate(180deg)",
                  color: "header.icon",
                  "&:hover": {
                    backgroundColor: "header.accent",
                  },
                }}
                onClick={onToggleSidebar}
              >
                <ViewSidebarRoundedIcon />
              </IconButton>
            </Tooltip>

            {/* New Chat Button */}
            <Tooltip title={"New chat"}>
              <IconButton
                edge="start"
                aria-label="newChat"
                onClick={onNewSession}
                size="small"
                sx={{
                  borderRadius: "4px",
                  marginRight: "10px",
                  color: "header.icon",
                  "&:hover": {
                    backgroundColor: "header.accent",
                  },
                }}
              >
                <AddRoundedIcon />
              </IconButton>
            </Tooltip>
          </>
        )}

        {/* App title */}
        <Typography component="div" noWrap sx={{ color: 'header.text' }}>
          🚴 AdventureWorks SQL Chat
        </Typography>

        {/* Left Spacer */}
        <Box sx={{ flexGrow: 1 }} />

        {false && <Tooltip title="Toggle Verbose Output">
          <CustomSwitch
            checked={verbose_output}
            onChange={handleVerboseSwitchToggle}
            thumbIconChecked={<FormatAlignJustifyIcon />}
            thumbIconUnchecked={<DensityLargeIcon />}
            thumbColorChecked="#492D66"
            thumbColorUnchecked="#492D66"
          />
        </Tooltip>}

        <Tooltip title="Go to Reports">
          <Button
            variant="outlined"
            startIcon={<AssessmentIcon />}
            onClick={() => navigate('/reports')}
            sx={{
              mr: 2,
              color: 'header.text',
              borderColor: 'header.icon',
              '&:hover': {
                backgroundColor: 'header.accent',
                borderColor: 'header.text',
              },
            }}
          >
            Reports
          </Button>
        </Tooltip>

        <Tooltip title="Toggle Dark Mode">
          <MaterialUISwitch
            checked={darkMode}
            onChange={handleDisplaySwitchToggle}
            sx={{ m: 1 }}
          />
        </Tooltip>

        <NotificationsMenu />

        <AccountMenu />
      </Toolbar>
    </AppBar>
  );
};

export default Header;
