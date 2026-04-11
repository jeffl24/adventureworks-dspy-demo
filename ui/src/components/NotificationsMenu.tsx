import { useState } from "react";
import { useDispatch, useSelector } from "react-redux";
import { AppDispatch, RootState } from "../store";
import { clearAllClearableNotifications, clearNotification, NotificationType } from "../redux/slices/notificationsSlice";
import { Badge, Box, Button, Divider, IconButton, ListItemIcon, Menu, MenuItem, Tooltip, Typography } from "@mui/material";
import NotificationsIcon from '@mui/icons-material/Notifications';
import ClearIcon from '@mui/icons-material/Clear';


const NotificationsMenu = () => {
  const [anchorEl, setAnchorEl] = useState<null | HTMLElement>(null);
  const open = Boolean(anchorEl);

  const { notifications } = useSelector((state: RootState) => state.notifications);
  const dispatch: AppDispatch = useDispatch();

  const hasClearableNotifications = notifications.some((notification) => notification.clearable);

  const handleMenuOpen = (event: React.MouseEvent<HTMLButtonElement>) => {
    setAnchorEl(event.currentTarget);
  };

  const handleMenuClose = () => {
    setAnchorEl(null);
  };

  const handleClearNotification = (e: React.MouseEvent<HTMLButtonElement>, id: string) => {
    e.stopPropagation();
    dispatch(clearNotification(id));
  };

  const handleClearAllClearable = () => {
    dispatch(clearAllClearableNotifications());
  };

  const getBadgeColor = () => {
    if (notifications.some(notification => notification.type === NotificationType.ERROR)) {
      return 'error';
    }
    if (notifications.some(notification => notification.type === NotificationType.WARNING)) {
      return 'warning';
    }
    return 'success';
  };

  return (
    <>
      {/* Notifications Button */}
      <Tooltip title="Notifications">
        <IconButton
          aria-label="notifications"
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
          <Badge badgeContent={notifications.length} color={getBadgeColor()}>
            <NotificationsIcon />
          </Badge>
        </IconButton>
      </Tooltip>

      {/* Notifications Menu */}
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
          borderRadius: "8px",
          padding: "10px 15px",
          boxShadow: 8,
          "& .MuiMenuItem-root": {
            borderRadius: "6px",
            margin: "4px 0",
          },
          "& .MuiPaper-root": {
            backgroundColor: "secondary.main",
          },
        }}
      >
        {notifications.length > 0 ? (
          [
            notifications.map((notification) => (
              <MenuItem
                key={notification.id}
                disableRipple
                sx={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  pointerEvents: "none", // Disable pointer events for the menuitem
                  '&:hover': {
                    backgroundColor: 'transparent', // Prevent hover background change
                  },
                }}
              >
                <Box display="flex" alignItems="center" sx={{ marginRight:"10px" }}>
                  {notification.type === NotificationType.WARNING && (
                    <ListItemIcon>
                      <NotificationsIcon color="warning" />
                    </ListItemIcon>
                  )}
                  {notification.type === NotificationType.ERROR && (
                    <ListItemIcon>
                      <NotificationsIcon color="error" />
                    </ListItemIcon>
                  )}
                  {notification.type === NotificationType.INFO && (
                    <ListItemIcon>
                      <NotificationsIcon sx={{ color: "#42A5F5" }} />
                    </ListItemIcon>
                  )}
                  <Typography variant="body2">
                    {notification.message}
                  </Typography>
                </Box>
                {notification.clearable && (
                  <IconButton
                    edge="end"
                    size="small"
                    onClick={(e) => handleClearNotification(e, notification.id)}
                    data-testid={`clear-button-${notification.id}`}
                    sx={{
                      "&:hover": { backgroundColor: "primary.main" },
                      marginLeft: "auto",
                      pointerEvents: 'auto', // Re-enable pointer events for the button
                      borderRadius: "6px",
                    }}
                  >
                    <ClearIcon fontSize="small" />
                  </IconButton>
                )}
              </MenuItem>
            )),
            hasClearableNotifications && (
              <Divider key="divider" sx={{ my: 1 }} />
            ),
            hasClearableNotifications && (
              <MenuItem
                key="clearAll"
                onClick={handleClearAllClearable}
                sx={{
                  pointerEvents: "none", // Disable pointer events for the menuitem
                  '&:hover': {
                    backgroundColor: 'transparent', // Prevent hover background change
                  },
                }}
              >
                <Button
                  fullWidth
                  variant="contained"
                  color="secondary"
                  disabled={!notifications.some((n) => n.clearable)}
                  sx={{
                    borderRadius: "6px",
                    textTransform: "none",
                    pointerEvents: 'auto', // Re-enable pointer events for the button
                    boxShadow: "none"
                  }}
                >
                  Clear Notifications
                </Button>
              </MenuItem>
            ),
          ].filter(Boolean) // Filter out any `false` or `undefined` values (for conditional rendering)
        ) : (
          <MenuItem onClick={handleMenuClose}>No new notifications</MenuItem>
        )}
      </Menu>
    </>
  );
};

export default NotificationsMenu;
