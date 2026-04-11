import CloseIcon from "@mui/icons-material/Close";
import SettingsIcon from "@mui/icons-material/Settings";
import {
  Box,
  DialogActions,
  DialogContent,
  DialogContentText,
  DialogTitle,
  Divider,
  FormControl,
  IconButton,
  List,
  ListItem,
  MenuItem,
  Select,
  Typography,
} from "@mui/material";
import React, { useEffect, useState } from "react";
import { useDispatch, useSelector } from "react-redux";
import {
  setDarkMode,
  setVerboseOutput,
} from "../../redux/slices/localSettingsSlice";
import { AppDispatch, RootState } from "../../store";
import {
  CustomButton,
  CustomDialog,
  ListItemButton,
  ListItemIcon,
  ListItemText,
  RightContent,
  Sidebar,
} from "./SettingsDialog.styles";
import { getAuthorizedHeaders } from "../../utils/authUtils";
import { deleteData } from "../../services/apiService";
import { API_USER_SESSIONS } from "../../constants";
import { addNotification, NotificationType } from "../../redux/slices/notificationsSlice";
import { useEmitter } from "../../hooks/useEmitter";

// Helper Component for Setting Rows
interface SettingsRowProps {
  label: string;
  control: React.ReactNode;
}

const SettingsRow: React.FC<SettingsRowProps> = ({ label, control }) => (
  <Box display="flex" justifyContent="space-between" alignItems="center">
    <Typography fontSize="0.875rem">{label}</Typography>
    {control}
  </Box>
);

interface SettingsDialogProps {
  open: boolean;
  onClose: () => void;
}

const SettingsDialog: React.FC<SettingsDialogProps> = ({ open, onClose }) => {
  const [selectedSection, setSelectedSection] = useState("general");
  const [deleteAllDialogOpen, setDeleteAllDialogOpen] = useState(false);
  const [deleteAllDialogButtonEnabled, setDeleteAllDialogButtonEnabled] = useState(true);
  const [deleteAllSettingButtonEnabled, setDeleteAllSettingButtonEnabled] = useState(true);

  const { darkMode, verbose_output } = useSelector((state: RootState) => state.localSettings);
  const { userHasActiveChat, userHasLoadedSessions } = useSelector((state: RootState) => state.uiState);
  
  const dispatch: AppDispatch = useDispatch();
  const emitter = useEmitter();

  useEffect(() => {
    setDeleteAllSettingButtonEnabled(userHasActiveChat || userHasLoadedSessions)
  }, [userHasActiveChat, userHasLoadedSessions])

  const handleThemeChange = (darkMode: boolean) => {
    dispatch(setDarkMode(darkMode));
  };

  const handleVerboseSwitch = (verbose: boolean) => {
    dispatch(setVerboseOutput(verbose));
  };

  const handleDeleteAllSessions = async () => {
    setDeleteAllDialogButtonEnabled(false);

    const headers = await getAuthorizedHeaders();

    try {
      await deleteData(API_USER_SESSIONS, {
        headers
      });
    } catch (error) {
      const errMsg =
        error instanceof Error
          ? `Error deleting all sessions: ${error.message}`
          : `An unknown error occurred deleting all user sessions.`;

      dispatch(
        addNotification({
          message: errMsg,
          clearable: true,
          type: NotificationType.WARNING,
        })
      );
      return;
    }

    // Close the delete all confirmation dialog
    setDeleteAllDialogOpen(false)

    // Send signal to update affected components (Sidebar/ChatArea)
    emitter.emit("all_sessions_deleted")

    setDeleteAllDialogButtonEnabled(true);
  }

  const renderSettingsContent = () => {
    switch (selectedSection) {
      case "general":
        return (
          <Box>
            {/** Theme Setting */}
            <SettingsRow
              label="Theme"
              control={
                <FormControl size="small" variant="outlined">
                  <Select
                    value={darkMode ? "dark" : "light"}
                    onChange={(e) =>
                      handleThemeChange(e.target.value === "dark")
                    }
                    displayEmpty
                    size="small"
                    sx={{ height: "32px" }}
                  >
                    <MenuItem value="dark">Dark</MenuItem>
                    <MenuItem value="light">Light</MenuItem>
                  </Select>
                </FormControl>
              }
            />
            <Divider sx={{ my: 1 }} />

            {/** Verbose Output Setting */}
            <SettingsRow
              label="Response Detail Level"
              control={
                <FormControl size="small" variant="outlined">
                  <Select
                    value={verbose_output ? "verbose" : "concise"}
                    onChange={(e) =>
                      handleVerboseSwitch(e.target.value === "verbose")
                    }
                    displayEmpty
                    size="small"
                    sx={{ height: "32px" }}
                  >
                    <MenuItem value="verbose">Verbose</MenuItem>
                    <MenuItem value="concise">Concise</MenuItem>
                  </Select>
                </FormControl>
              }
            />
            <Divider sx={{ my: 1 }} />

            {/** Delete All Sessions */}
            <SettingsRow
              label="Delete All Sessions"
              control={
                <CustomButton
                  disabled={!deleteAllSettingButtonEnabled}
                  variant="contained"
                  color="error"
                  onClick={() => setDeleteAllDialogOpen(true)}
                >
                  Delete All
                </CustomButton>
              }
            />
          </Box>
        );
      default:
        return <Typography>Select a section to view settings</Typography>;
    }
  };

  return (
    <>
      {deleteAllDialogOpen ? (
        <CustomDialog
          open={true}
          onClose={() => setDeleteAllDialogOpen(false)}
          fullWidth
          maxWidth="sm"
        >
          <DialogTitle>Delete All User Sessions</DialogTitle>
          <DialogContent>
            <DialogContentText id="confirm-delete-dialog-description">
              Are you sure you want to delete all sessions? This action cannot
              be undone.
            </DialogContentText>
          </DialogContent>
          <DialogActions>
            <CustomButton
              onClick={() => setDeleteAllDialogOpen(false)}
              sx={{
                color: "text.primary"
              }}
            >
              Cancel
            </CustomButton>
            <CustomButton
              disabled={!deleteAllDialogButtonEnabled}
              onClick={handleDeleteAllSessions}
              color="error"
              variant="contained"
            >
              Confirm Delete
            </CustomButton>
          </DialogActions>
        </CustomDialog>
      ) : (
        <CustomDialog open={open} onClose={onClose} fullWidth maxWidth="sm">
          <DialogTitle>
            Settings
            <IconButton
              onClick={onClose}
              sx={{
                position: "absolute",
                right: 8,
                top: 8,
              }}
              size="small"
            >
              <CloseIcon />
            </IconButton>
          </DialogTitle>
          <DialogContent sx={{ paddingLeft: "12px" }}>
            <Box display="flex" height="100%" paddingRight="0px">
              {/* Left Menu */}
              <Sidebar>
                <List>
                  <ListItem disablePadding>
                    <ListItemButton
                      selected={selectedSection === "general"}
                      onClick={() => setSelectedSection("general")}
                    >
                      <ListItemIcon>
                        <SettingsIcon fontSize="small" />
                      </ListItemIcon>
                      <ListItemText primary="General" />
                    </ListItemButton>
                  </ListItem>
                </List>
              </Sidebar>

              {/* Right Content */}
              <RightContent>{renderSettingsContent()}</RightContent>
            </Box>
          </DialogContent>
        </CustomDialog>
      )}
    </>
  );
};

export default SettingsDialog;
