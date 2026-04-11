import AccountCircleIcon from '@mui/icons-material/AccountCircle';
import LogoutIcon from '@mui/icons-material/Logout';
import SettingsIcon from '@mui/icons-material/Settings';
import TokenIcon from '@mui/icons-material/Token';
import {
  Divider,
  IconButton,
  ListItemIcon,
  Menu,
  Tooltip,
} from "@mui/material";
import { useState } from "react";
import { useSelector } from "react-redux";
import { RootState } from "../../store";
import SettingsDialog from "../SettingsDialog/SettingsDialog";
import { CustomMenuItem } from './AccountMenu.styles';


const AccountMenu = () => {
  const [anchorEl, setAnchorEl] = useState<null | HTMLElement>(null);
  const [settingsDialogOpen, setSettingsDialogOpen] = useState(false);
  const { token_quota, usage } = useSelector((state: RootState) => state.token)
  const open = Boolean(anchorEl);
  const tokenStr = `${usage} / ${token_quota === -1 ? '∞' : token_quota}`;
  
  const handleMenuOpen = (event: React.MouseEvent<HTMLButtonElement>) => {
    setAnchorEl(event.currentTarget);
  };

  const handleMenuClose = () => {
    setAnchorEl(null);
  };

  const handleSettingsDialogOpen = () => {
    handleMenuClose();
    setSettingsDialogOpen(true);
  };

  return (
    <>
      {/* Account Button */}
      <Tooltip title="Account">
        <IconButton
          aria-label="account"
          onClick={handleMenuOpen}
          size="small"
          sx={{
            borderRadius: "4px",
            color: "header.icon",
            "&:hover": {
              backgroundColor: "header.accent",
            },
          }}
        >
          <AccountCircleIcon />
        </IconButton>
      </Tooltip>

      {/* Pop-up Menu for Account Button */}
      <Menu
        anchorEl={anchorEl}
        open={open}
        onClose={handleMenuClose}
        anchorOrigin={{
          vertical: "bottom",
          horizontal: "right",
        }}
        transformOrigin={{
          vertical: "top",
          horizontal: "right",
        }}
        sx={{
          "& .MuiPaper-root": {
            backgroundColor: "secondary.main",
          },
        }}
      >
        <CustomMenuItem
          sx={{ pointerEvents: "none" }} // Disables interaction
        >
          <ListItemIcon>
            <TokenIcon fontSize="small" />
          </ListItemIcon>
          {tokenStr}
        </CustomMenuItem>

        <Divider sx={{ marginX: 2 }} />

        <CustomMenuItem
          onClick={handleSettingsDialogOpen}
        >
          <ListItemIcon>
            <SettingsIcon fontSize="small" />
          </ListItemIcon>
          Settings
        </CustomMenuItem>

        <Divider sx={{ marginX: 2 }} />

        <CustomMenuItem disabled>
          <ListItemIcon>
            <LogoutIcon fontSize="small" />
          </ListItemIcon>
          Logout
        </CustomMenuItem>
      </Menu>

      {/* Settings Dialog */}
      <SettingsDialog
        open={settingsDialogOpen}
        onClose={() => setSettingsDialogOpen(false)}
      />
    </>
  );
};

export default AccountMenu;
