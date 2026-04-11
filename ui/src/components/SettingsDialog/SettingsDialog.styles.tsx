import {
  Box,
  Button,
  Dialog,
  FormControl,
  ListItemButton as MuiListItemButton,
  ListItemIcon as MuiListItemIcon,
  ListItemText as MuiListItemText,
  styled,
} from "@mui/material";

export const Sidebar = styled(Box)({
  width: "20%",
  display: "flex",
  flexDirection: "column",
  alignItems: "flex-start",
});

export const ListItemButton = styled(MuiListItemButton)(({ theme }) => ({
  padding: "4px 8px",
  borderRadius: "4px",
  "&.Mui-selected": {
    backgroundColor: theme.palette.primary.main,
    "&:hover": {
      backgroundColor: theme.palette.primary.main,
    },
  },
  "&:hover": {
    backgroundColor: "inherit",
  },
}));

export const ListItemIcon = styled(MuiListItemIcon)({
  minWidth: "28px",
});

export const ListItemText = styled(MuiListItemText)({
  "& .MuiTypography-root": {
    fontSize: "0.875rem",
  },
});

export const RightContent = styled(Box)({
  flex: 1,
  paddingLeft: "48px",
  fontSize: "0.6rem",
});

export const CustomDialog = styled(Dialog)({
  '& .MuiPaper-root': {
    boxShadow: 'none',
  },
});

export const CustomFormControl = styled(FormControl)({
  fontSize: "0.875rem",
  '& .MuiSelect-root': {
    fontSize: "0.875rem",
  },
});

export const CustomButton = styled(Button)({
  textTransform: "none",
  fontWeight: "bold",
  fontSize: "0.875rem",
  height: "32px",
});