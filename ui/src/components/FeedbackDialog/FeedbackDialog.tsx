import React, { useState } from 'react';
import { Box, IconButton, TextField, Button } from '@mui/material';
import CloseIcon from '@mui/icons-material/Close';
import CheckIcon from '@mui/icons-material/Check';
import { StyledChip } from './FeedbackDialog.styles';

interface FeedbackDialogProps {
  onClose: () => void;
  onSubmit: (feedback: string) => void;
}

const FeedbackDialog: React.FC<FeedbackDialogProps> = ({ onClose, onSubmit }) => {
  const [inputValue, setInputValue] = useState<string>("");
  const [selectedChips, setSelectedChips] = useState<string[]>([]);
  const [submitEnabled, setSubmitEnabled] = useState<boolean>(false);

  const chips = [
    'Not factually correct',
    'Offensive/Unsafe',
    "Didn't fully follow instructions",
    'Other',
  ];

  const updateSubmitEnabled = (input: string, chips: string[]) => {
    setSubmitEnabled(input !== "" || chips.length > 0);
  };

  const handleChipClick = (chip: string) => {
    const updatedChips = selectedChips.includes(chip)
      ? selectedChips.filter((selected) => selected !== chip)  // Deselect chip
      : [...selectedChips, chip];  // Select chip

    setSelectedChips(updatedChips);
    updateSubmitEnabled(inputValue, updatedChips);
  };

  const handleInputChanged = (event: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => {
    let input = event.target.value;

    setInputValue(input);
    updateSubmitEnabled(input, selectedChips);
  };

  const handleSubmit = () => {
    let chipSelectionStrings = selectedChips.map(chipStr => `[${chipStr}]`).join(' ')

    onSubmit(`${chipSelectionStrings} ${inputValue}`);
    setInputValue('');
    setSelectedChips([])
    onClose();
  };

  return (
    <Box
      sx={{
        border: '1px solid #ccc',
        borderRadius: '16px',
        padding: '16px',
        marginTop: '8px',
        backgroundColor: 'primary.main',
        width: "100%",
      }}
    >
      <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 2 }}>
        <Box component="span">What influenced your rating? (Optional)</Box>
        <IconButton
          aria-label="close"
          onClick={onClose}
          size="small"
          sx={{
            "&:hover": {
              backgroundColor: "secondary.main",
            },
          }}
        >
          <CloseIcon />
        </IconButton>
      </Box>

      <Box sx={{ display: 'flex', justifyContent: 'left', mb: 2, gap: "8px" }}>
        {chips.map(chip => (
          <StyledChip
            key={chip}
            label={chip}
            variant="outlined"
            onClick={() => handleChipClick(chip)}
            selected={selectedChips.includes(chip)}
            icon={selectedChips.includes(chip) ? <CheckIcon /> : undefined}
            className={selectedChips.includes(chip) ? 'Mui-selected' : ''}
          />
        ))}
      </Box>

      <TextField
        variant="outlined"
        fullWidth
        value={inputValue}
        placeholder="(Optional) Provide additional feedback"
        onChange={handleInputChanged}
        sx={{ mb: 2 }}
      />

      <Box sx={{ display: 'flex', justifyContent: 'flex-end' }}>
        <Button
          variant="contained"
          disabled={!submitEnabled}
          onClick={handleSubmit}
          sx={{
            color: submitEnabled ? "text.primary" : "secondary.main",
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
          Submit
        </Button>
      </Box>
    </Box>
  );
};

export default FeedbackDialog;