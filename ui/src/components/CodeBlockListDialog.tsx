import { Button, Dialog, DialogActions, DialogContent, DialogTitle, Divider, List, ListItem, ListItemText } from "@mui/material";
import React from "react";
import CodeBox from "./CodeBox";

interface RequestData {
  url: string;
  params: { [key: string]: any };
  output_instructions: string;
}

interface ListDialogProps {
  items: string[] | RequestData[];
  title: string;
  item_header: string;
  language: string;
  open: boolean;
  onClose: () => void;
}

const CodeBlockListDialog: React.FC<ListDialogProps> = ({ items, title, item_header, language, open, onClose }) => {
  let itemsAreRequests = typeof items[0] === 'object' && 'url' in items[0];
  let listItems: string[] = itemsAreRequests
    ? (items as RequestData[]).map((i) => JSON.stringify(i, null, 2))
    : (items as string[]);

  return (
    <Dialog
        open={open}
        onClose={onClose}
        fullWidth
        maxWidth="md"
      >
        <DialogTitle>{title}</DialogTitle>
        <DialogContent
          dividers
          sx={{
            overflowY: "auto",
            "&::-webkit-scrollbar": {
              width: "10px",
            },
            "&::-webkit-scrollbar-track": {
              background: "background.paper",
            },
            "&::-webkit-scrollbar-thumb": {
              backgroundColor: "#888",
              borderRadius: "10px",
            },
            "&::-webkit-scrollbar-thumb:hover": {
              background: "#555",
            },
          }}
        >
          <List>
            {listItems.map((item, index) => (
              <React.Fragment key={index}>
                <ListItem
                  sx={{
                    display: 'flex',
                    flexDirection: 'column',
                    alignItems: 'flex-start',
                  }}
                >
                  <ListItemText
                    primary={`${item_header} ${index + 1}`}
                  />
                  <CodeBox
                    children={item}
                    language={language}
                  />
                </ListItem>
                {index < items.length - 1 && <Divider />}
              </React.Fragment>
            ))}
          </List>
        </DialogContent>
        <DialogActions>
          <Button
            onClick={onClose}
            variant="contained"
            sx={{
              color: "text.primary",
              boxShadow: 'none',
              '&:hover': {
                backgroundColor: "secondary.main",
                boxShadow: 'none',
              },
              "&.Mui-disabled": {
                backgroundColor: "primary.main"
              }
            }}
          >
            Close
          </Button>
        </DialogActions>
      </Dialog>
  );
};

export default CodeBlockListDialog;