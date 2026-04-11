import { render, screen, fireEvent } from '@testing-library/react';
import FeedbackDialog from '../components/FeedbackDialog/FeedbackDialog';
import '@testing-library/jest-dom';
import { vi } from 'vitest';

describe('FeedbackDialog Component', () => {
  const onCloseMock = vi.fn();
  const onSubmitMock = vi.fn();

  const setup = () => {
    return render(<FeedbackDialog onClose={onCloseMock} onSubmit={onSubmitMock} />);
  };

  test('renders correctly', () => {
    setup();
    
    expect(screen.getByText('What influenced your rating? (Optional)')).toBeInTheDocument();
    expect(screen.getByPlaceholderText('(Optional) Provide additional feedback')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Submit/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Submit/i })).toBeDisabled(); // Initially disabled
  });

  test('enables submit button when a chip is selected', () => {
    setup();

    const chip = screen.getByText('Not factually correct');
    fireEvent.click(chip);
    
    const chipContainer = chip.closest('.MuiChip-root');
    expect(chipContainer).toHaveClass('Mui-selected');
    expect(screen.getByRole('button', { name: /Submit/i })).not.toBeDisabled();
  });

  test('enables submit button when input is provided', () => {
    setup();

    const inputField = screen.getByPlaceholderText('(Optional) Provide additional feedback');
    fireEvent.change(inputField, { target: { value: 'This is feedback' } });

    expect(screen.getByRole('button', { name: /Submit/i })).not.toBeDisabled();
  });

  test('disables submit button when input and chips are cleared', () => {
    setup();

    const inputField = screen.getByPlaceholderText('(Optional) Provide additional feedback');
    fireEvent.change(inputField, { target: { value: 'This is feedback' } });
    
    expect(screen.getByRole('button', { name: /Submit/i })).not.toBeDisabled();

    fireEvent.change(inputField, { target: { value: '' } });
    expect(screen.getByRole('button', { name: /Submit/i })).toBeDisabled();
  });

  test('calls onSubmit with the correct feedback when form is submitted', () => {
    setup();

    const inputField = screen.getByPlaceholderText('(Optional) Provide additional feedback');
    const chip = screen.getByText('Not factually correct');
    const submitButton = screen.getByRole('button', { name: /Submit/i });

    fireEvent.change(inputField, { target: { value: 'This is my feedback' } });
    fireEvent.click(chip);

    fireEvent.click(submitButton);

    expect(onSubmitMock).toHaveBeenCalledWith('[Not factually correct] This is my feedback');
    expect(onCloseMock).toHaveBeenCalled();
  });

  test('closes the dialog when close button is clicked', () => {
    setup();

    const closeButton = screen.getByRole('button', { name: /Close/i });
    fireEvent.click(closeButton);

    expect(onCloseMock).toHaveBeenCalled();
  });
});