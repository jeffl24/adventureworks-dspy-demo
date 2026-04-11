import { screen, fireEvent } from '@testing-library/react';
import ChatInput from '../components/ChatInput';
import { vi } from 'vitest';
import { renderWithProvider } from './utils/renderWithProvider';

describe('ChatInput Component', () => {
  beforeAll(() => {
    // Mock URL methods
    global.URL.createObjectURL = vi.fn(() => 'mocked-url');
    global.URL.revokeObjectURL = vi.fn();
  });

  afterAll(() => {
    // Clean up mocks
    (global.URL.createObjectURL as any).mockReset();
    (global.URL.revokeObjectURL as any).mockReset();
  });

  const mockOnKeyDown = vi.fn();
  const mockOnInputChange = vi.fn();
  const mockOnSend = vi.fn();
  const mockOnRegenerate = vi.fn();
  const mockOnFilesSelected = vi.fn();
  const mockOnRemoveFile = vi.fn();

  const defaultProps = {
    inputValue: "",
    onKeyDown: mockOnKeyDown,
    onInputChange: mockOnInputChange,
    onSend: mockOnSend,
    onRegenerate: mockOnRegenerate,
    onFilesSelected: mockOnFilesSelected,
    selectedFiles: [],
    onRemoveFile: mockOnRemoveFile,
  };

  beforeEach(() => {
    vi.clearAllMocks();
  });

  test('renders input, file upload button, and send button', () => {
    renderWithProvider(<ChatInput {...defaultProps} />);

    expect(screen.getByPlaceholderText('Type your message...')).toBeInTheDocument();
    expect(screen.getByTestId("submit-button")).toBeInTheDocument();
    expect(screen.getByLabelText("Add images")).toBeInTheDocument();
  });

  test('handles file selection', () => {
    renderWithProvider(<ChatInput {...defaultProps} />);

    const file = new File(['test'], 'test.png', { type: 'image/png' });
    const input = screen.getByTestId('file-input');

    fireEvent.change(input, { target: { files: [file] } });

    expect(mockOnFilesSelected).toHaveBeenCalledWith([file]);
  });

  test('displays selected files and allows removal', () => {
    const files = [
      new File(['test1'], 'test1.png', { type: 'image/png' }),
      new File(['test2'], 'test2.jpg', { type: 'image/jpeg' }),
    ];

    renderWithProvider(
      <ChatInput
        {...defaultProps}
        selectedFiles={files}
      />
    );

    expect(screen.getByText('test1.png')).toBeInTheDocument();
    expect(screen.getByText('test2.jpg')).toBeInTheDocument();

    const deleteButtons = screen.getAllByTestId('CloseIcon');
    fireEvent.click(deleteButtons[0]);

    expect(mockOnRemoveFile).toHaveBeenCalledWith(0);
  });

  test('calls onInputChange when input changes', () => {
    const { container } = renderWithProvider(
      <ChatInput
        {...defaultProps}
        inputValue=""
        onKeyDown={mockOnKeyDown}
        onInputChange={mockOnInputChange}
        onSend={mockOnSend}
        onRegenerate={mockOnRegenerate}
      />
    );
    const textarea = screen.getByPlaceholderText('Type your message...');
    fireEvent.change(textarea, { target: { value: 'Hello' } });

    expect(mockOnInputChange).toHaveBeenCalledTimes(1);

    // Simulate state change as it would happen in a real component
    renderWithProvider(
      <ChatInput
        {...defaultProps}
        inputValue="Hello"
        onKeyDown={mockOnKeyDown}
        onInputChange={mockOnInputChange}
        onSend={mockOnSend}
        onRegenerate={mockOnRegenerate}
      />,
      undefined,
      { container }
    );

    // Verify that the textarea now reflects the updated value
    expect((screen.getByPlaceholderText('Type your message...') as HTMLTextAreaElement).value).toBe('Hello');
  });

  test('calls onKeyDown when a key is pressed', () => {
    renderWithProvider(
      <ChatInput
        {...defaultProps}
        inputValue=""
        onKeyDown={mockOnKeyDown}
        onInputChange={mockOnInputChange}
        onSend={mockOnSend}
        onRegenerate={mockOnRegenerate}
      />
    );
    const textarea = screen.getByPlaceholderText('Type your message...');
    fireEvent.keyDown(textarea, { key: 'Enter', code: 'Enter', charCode: 13 });

    expect(mockOnKeyDown).toHaveBeenCalledTimes(1);
    expect(mockOnKeyDown).toHaveBeenCalledWith(expect.objectContaining({ key: 'Enter' }));
  });

  test('calls onSend when the Send button is clicked', () => {
    renderWithProvider(
      <ChatInput
        {...defaultProps}
        inputValue="Test message"
        onKeyDown={mockOnKeyDown}
        onInputChange={mockOnInputChange}
        onSend={mockOnSend}
        onRegenerate={mockOnRegenerate}
      />
    );
    const button = screen.getByTestId("submit-button");
    fireEvent.click(button);

    expect(mockOnSend).toHaveBeenCalledTimes(1);
  });

  test("renders user error message on fatal error, and disables input", () => {
    const mockErrorMessage = "This is a mocked error message";

    renderWithProvider(
      <ChatInput
        {...defaultProps}
        inputValue=""
        onKeyDown={mockOnKeyDown}
        onInputChange={mockOnInputChange}
        onSend={mockOnSend}
        onRegenerate={mockOnRegenerate}
      />,
      {
        error: {
          fatalErrors: [
            {
              message: "",
              userMessage: mockErrorMessage,
            },
          ],
          retriedErrors: [],
        },
      }
    );

    expect(screen.getByPlaceholderText(mockErrorMessage)).toBeInTheDocument();
    expect(screen.getByRole("textbox")).toBeDisabled();
  });
});