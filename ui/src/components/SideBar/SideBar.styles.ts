import { ListItem, ListItemText, styled } from "@mui/material";

interface StyledListItemProps {
  selected: boolean;
}

export const DrawerHeader = styled("div")(({ theme }) => ({
  display: "flex",
  alignItems: "center",
  padding: theme.spacing(0, 2),
  // necessary for content to be below app bar
  ...theme.mixins.toolbar,
  justifyContent: "space-between",
}));

export const ScrollableListArea = styled("div")(({ theme }) => ({
  overflowY: "auto",
  "&::-webkit-scrollbar": {
    width: "10px",
  },
  "&::-webkit-scrollbar-track": {
    background: theme.palette.background.paper,
  },
  "&::-webkit-scrollbar-thumb": {
    backgroundColor: "#888",
    borderRadius: "10px",
  },
  "&::-webkit-scrollbar-thumb:hover": {
    background: "#555",
  },
}));

export const StyledListItem = styled(ListItem)(({ theme }) => ({
  position: "relative",
  overflow: "hidden",
  display: "flex", // Use flex to manage dynamic layout
  alignItems: "center",
  paddingRight: "0px", // To remove extra space caused by secondary actions
  transition: 'background-color 0.3s ease',

  "&:hover .MuiListItemSecondaryAction-root": {
    width: "25px", // Show button width when hovered
    opacity: 1,
  },

  "&:hover .fade-overlay": {
    background: `linear-gradient(to right, transparent, ${theme.palette.action.hover})`,
  },
}));

export const TextWrapper = styled('div')({
  position: 'relative',
  flex: '1',
  overflow: 'hidden',
  whiteSpace: 'nowrap',
});

export const StyledListItemText = styled(ListItemText)({
  overflow: 'hidden',
  whiteSpace: 'nowrap',
  textOverflow: 'ellipsis',
});

export const FadeOverlay = styled('div')<StyledListItemProps>(({ theme, selected }) => ({
  position: 'absolute',
  top: 0,
  right: 0,
  width: '50px',  // Changes the fade width
  height: '100%',
  background: selected
    ? `linear-gradient(to right, transparent, ${theme.palette.action.hover})`
    : `linear-gradient(to right, transparent, ${theme.palette.background.paper})`,
  pointerEvents: 'none',
  zIndex: 1,
}));

export const StyledSecondaryAction = styled('div')<StyledListItemProps>(({ selected }) => ({
  display: 'flex',
  alignItems: 'center',
  transition: 'width 0.3s, opacity 0.3s',
  width: selected ? '25px' : '0px',
  opacity: selected ? 1 : 0,
}));