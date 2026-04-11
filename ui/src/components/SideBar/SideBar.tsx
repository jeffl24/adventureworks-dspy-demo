import {
  Drawer,
  IconButton,
  List,
  ListItemButton,
  ListSubheader,
  Menu,
  MenuItem,
  Tooltip,
} from "@mui/material";
import AddRoundedIcon from "@mui/icons-material/AddRounded";
import ViewSidebarRoundedIcon from "@mui/icons-material/ViewSidebarRounded";
import MoreHorizRoundedIcon from "@mui/icons-material/MoreHorizRounded";
import { SIDEBAR_WIDTH_PIXELS } from "../../constants";
import { UserSession } from "../../hooks/useSidebar";
import { useEffect, useRef, useState } from "react";
import {
  DrawerHeader,
  FadeOverlay,
  ScrollableListArea,
  StyledListItem,
  StyledListItemText,
  StyledSecondaryAction,
  TextWrapper,
} from "./SideBar.styles";
import DeleteOutlineOutlinedIcon from '@mui/icons-material/DeleteOutlineOutlined';
import EditOutlinedIcon from '@mui/icons-material/EditOutlined';

interface SideBarInputProps {
  open: boolean;
  userSessions: Map<string, UserSession[]>;
  onToggleSidebar: () => void;
  onLoadSession: (sessionID: string) => Promise<void>;
  onNewSession: () => void;
  onDeleteSession: (sessionID: string) => Promise<void>
}

const SideBar: React.FC<SideBarInputProps> = ({
  open,
  userSessions,
  onToggleSidebar,
  onLoadSession,
  onNewSession,
  onDeleteSession,
}) => {
  const headerRef = useRef<HTMLDivElement>(null);
  const [headerHeight, setHeaderHeight] = useState<number>(0);
  const [selectedSessionID, setSelectedSessionID] = useState<string | null>(null);
  const [interactionSessionID, setInteractionSessionID] = useState<string | null>(null);
  const [menuAnchorEl, setMenuAnchorEl] = useState<null | HTMLElement>(null);

  useEffect(() => {
    if (headerRef.current) {
      setHeaderHeight(headerRef.current.clientHeight);
    }
  }, [headerRef]);

  const handleSessionSelect = (sessionID: string) => {
    setSelectedSessionID(sessionID);
    onLoadSession(sessionID);
  };

  const handleNewChat = () => {
    setSelectedSessionID(null);
    onNewSession();
  }

  const handleMenuOpen = (event: React.MouseEvent<HTMLElement>, sessionID: string) => {
    event.stopPropagation();
    setMenuAnchorEl(event.currentTarget);
    setInteractionSessionID(sessionID);
  };

  const handleMenuClose = () => {
    setMenuAnchorEl(null);
    setInteractionSessionID(null);
  };

  const sessionInFocus = (sessionID: string) => {
    const selected = selectedSessionID === sessionID;
    const interacted = interactionSessionID === sessionID && !!menuAnchorEl;
    return selected || interacted;
  };

  return (
    <Drawer
      sx={{
        width: SIDEBAR_WIDTH_PIXELS,
        flexShrink: 0,
        "& .MuiDrawer-paper": {
          width: SIDEBAR_WIDTH_PIXELS,
          boxSizing: "border-box",
        },
      }}
      variant="persistent"
      anchor="left"
      open={open}
    >
      <DrawerHeader ref={headerRef}>
        <Tooltip title="Close sidebar" placement="right">
          <IconButton
            onClick={onToggleSidebar}
            size="small"
            sx={{
              borderRadius: "4px",
              "&:hover": {
                backgroundColor: "secondary.main",
              },
            }}
          >
            <ViewSidebarRoundedIcon
              sx={{
                transform: "rotate(180deg)",
                fontSize: "24px",
              }}
            />
          </IconButton>
        </Tooltip>
        <Tooltip title="New chat">
          <IconButton
            onClick={handleNewChat}
            size="small"
            sx={{
              borderRadius: "4px",
              "&:hover": {
                backgroundColor: "secondary.main",
              },
            }}
          >
            <AddRoundedIcon
              sx={{
                fontSize: "24px",
              }}
            />
          </IconButton>
        </Tooltip>
      </DrawerHeader>
      <ScrollableListArea style={{ height: `calc(100% - ${headerHeight}px)` }}>
        {[...userSessions.entries()].map(([monthYearStr, sessions], index) => (
          <List
            key={monthYearStr}
            sx={{ paddingBottom: "25px" }}
            subheader={
              <ListSubheader
                component="div"
                id={`nested-list-subheader-${index}`}
                sx={{
                  fontSize: "0.75rem",
                  fontWeight: "bold",
                  lineHeight: "1.5",
                  marginBottom: "4px",
                }}
              >
                {monthYearStr}
              </ListSubheader>
            }
          >
            {sessions.map(({ summary_title, session_id }, sessionIndex) => (
              <StyledListItem
                key={`${summary_title}-${sessionIndex}`}
                disablePadding
              >
                <Tooltip title={summary_title} placement="right">
                  <ListItemButton
                    onClick={() => handleSessionSelect(session_id)}
                    sx={{
                      display: "flex",
                      alignItems: "center",
                      paddingTop: "2px",
                      paddingBottom: "2px",
                      backgroundColor: sessionInFocus(session_id)
                        ? "action.selected"
                        : "transparent",
                    }}
                    disableRipple
                  >
                    <TextWrapper>
                      <StyledListItemText
                        primary={summary_title}
                        primaryTypographyProps={{
                          style: {
                            fontSize: "0.875rem",
                          },
                        }}
                      />
                      <FadeOverlay
                        className="fade-overlay"
                        selected={sessionInFocus(session_id)}
                      />
                    </TextWrapper>
                    <StyledSecondaryAction
                      className="MuiListItemSecondaryAction-root"
                      selected={sessionInFocus(session_id)}
                    >
                      <Tooltip title="Options" placement="top">
                        <IconButton
                          onClick={(e) => handleMenuOpen(e, session_id)}
                          sx={{
                            color: "grey",
                            "&:hover": {
                              color: "white",
                            },
                          }}
                          size="small"
                        >
                          <MoreHorizRoundedIcon />
                        </IconButton>
                      </Tooltip>
                    </StyledSecondaryAction>
                  </ListItemButton>
                </Tooltip>
              </StyledListItem>
            ))}
          </List>
        ))}
      </ScrollableListArea>

      <Menu
        anchorEl={menuAnchorEl}
        open={Boolean(menuAnchorEl)}
        onClose={handleMenuClose}
      >
        <MenuItem onClick={() => {}} sx={{ fontSize: "0.875rem" }} disabled>
          <EditOutlinedIcon
            fontSize="small"
            sx={{ color: "text.primary", fontSize: "1rem", marginRight: 1 }}
          />
          Rename
        </MenuItem>
        <MenuItem
          onClick={() => {
            if (interactionSessionID) {
              onDeleteSession(interactionSessionID);
            }
            handleMenuClose();
          }}
          sx={{ color: "error.main", fontSize: "0.875rem" }}
        >
          <DeleteOutlineOutlinedIcon
            fontSize="small"
            sx={{ color: "error.main", fontSize: "1rem", marginRight: 1 }}
          />
          Delete
        </MenuItem>
      </Menu>
    </Drawer>
  );
};

export default SideBar;
