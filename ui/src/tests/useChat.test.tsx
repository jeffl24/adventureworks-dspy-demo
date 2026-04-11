import { renderHook, act } from '@testing-library/react';
import { vi, Mock } from 'vitest';
import useChat from '../hooks/useChat';
import { fetchEventSource } from '@microsoft/fetch-event-source';
import { Provider } from 'react-redux';
import { Message, MessageType } from '../types';
import { createTestStore } from './utils/createTestStore';

vi.mock('@microsoft/fetch-event-source', () => ({
  fetchEventSource: vi.fn(),
}));

vi.mock('../lib/auth', () => ({
  getAuthSession: vi.fn().mockResolvedValue({
    tokens: {
      accessToken: 'mock-token'
    }
  })
}));

const wrapper = ({ children }: { children: React.ReactNode }) => (
  <Provider store={createTestStore()}>{children}</Provider>
);

describe('useChat Hook', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    (fetchEventSource as Mock).mockClear();
  });

  test('should initialize with empty messages and inputValue', () => {
    const mockLoadedMessages: Message[] = [];
    const { result } = renderHook(() => useChat(mockLoadedMessages), { wrapper });

    expect(result.current.messages).toEqual([]);
    expect(result.current.inputValue).toBe('');
  });

  test('should update inputValue when setInputValue is called', () => {
    const mockLoadedMessages: Message[] = [];
    const { result } = renderHook(() => useChat(mockLoadedMessages), { wrapper });

    act(() => {
      result.current.setInputValue('Test message');
    });

    expect(result.current.inputValue).toBe('Test message');
  });

  test('should add a user message to messages when handleSendMessage is called', async () => {
    const mockLoadedMessages: Message[] = [];
    const { result } = renderHook(() => useChat(mockLoadedMessages), { wrapper });

    const mockMessage = 'Hello';

    await act(async () => {
      result.current.handleSendMessage(mockMessage);
    });

    expect(result.current.messages).toHaveLength(2);
    expect(result.current.messages[0]).toEqual({
      message: mockMessage,
      type: MessageType.USER,
      index: 0,
      input: mockMessage
    });
    expect(result.current.inputValue).toBe('');
  });

  test('should handle receiving a message and update messages accordingly', async () => {
    const mockLoadedMessages: Message[] = [];
    const { result } = renderHook(() => useChat(mockLoadedMessages), { wrapper });

    const mockData = JSON.stringify({
      answer: 'AI Response',
      node_type: "agent"
    });

    await act(async () => {
      result.current.handleSendMessage('Hello');
    });

    // Simulating the onmessage callback
    act(() => {
      const onMessageCallback = (fetchEventSource as Mock).mock.calls[0][1].onmessage;
      onMessageCallback({ event: 'data', data: mockData });
    });

    expect(result.current.messages).toHaveLength(2); // 1 user message + 1 AI message
    expect(result.current.messages[1]).toEqual({
      message: 'AI Response',
      type: MessageType.RESPONSE,
      index: 1
    });
  });

  test('should use llm stream endpoint when files are present', async () => {
    const mockLoadedMessages: Message[] = [];
    const { result } = renderHook(() => useChat(mockLoadedMessages), { wrapper });

    const mockFile = new File(['test'], 'test.png', { type: 'image/png' });

    await act(async () => {
      await result.current.handleSendMessage('Hello with image', [mockFile]);
    });

    expect(fetchEventSource).toHaveBeenCalledWith(
      expect.stringContaining('/private/llm/stream'),
      expect.any(Object)
    );

    // Verify FormData was used
    const options = (fetchEventSource as Mock).mock.calls[0][1];
    expect(options.body instanceof FormData).toBeTruthy();
  });

  test('should use rag stream endpoint when no files are present', async () => {
    const mockLoadedMessages: Message[] = [];
    const { result } = renderHook(() => useChat(mockLoadedMessages), { wrapper });

    const mockMessage = 'Hello without image';

    await act(async () => {
      result.current.handleSendMessage(mockMessage);
    });

    expect(fetchEventSource).toHaveBeenCalledWith(
      expect.stringContaining('/private/rag/stream'),
      expect.any(Object)
    );

    // Verify JSON was used
    const options = (fetchEventSource as Mock).mock.calls[0][1];
    expect(options.headers['Content-Type']).toBe('application/json');
    expect(typeof options.body).toBe('string');
  });
});