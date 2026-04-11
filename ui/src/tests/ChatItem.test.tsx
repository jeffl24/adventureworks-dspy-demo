import { screen } from "@testing-library/react";
import ChatItem from "../components/ChatItem";
import { Message, MessageType } from "../types";
import { renderWithProvider } from "./utils/renderWithProvider";


describe("ChatItem Component", () => {
  const mockMessage: Message = {
    message: "Hello, World!",
    index: 0,
    type: MessageType.RESPONSE,
    sources: [{ source: "text_docs/doc1.pdf", page_number: 2 }]
  };

  test("renders the message text", () => {
    renderWithProvider(<ChatItem message={mockMessage} isLastItem={true} onScrollToElement={() => {}}/>);
    expect(screen.getByText("Hello, World!")).toBeInTheDocument();
  });

  test("renders user error message on retryable error", async () => {
    const mockErrorMessage = "This is a mocked error message";
    renderWithProvider(
      <ChatItem
        message={mockMessage}
        isLastItem={true}
        onScrollToElement={() => {}}
      />,
      {
        error: {
          fatalErrors: [],
          retriedErrors: [],
          retryableError: {
            message: "",
            userMessage: mockErrorMessage,
          }
        },
      }
    );

    expect(screen.getByText(mockErrorMessage)).toBeInTheDocument();
  });
});