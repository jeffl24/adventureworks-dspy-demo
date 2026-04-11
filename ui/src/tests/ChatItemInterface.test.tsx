import { fireEvent, screen, waitFor } from "@testing-library/react";
import { Message, MessageType } from "../types";
import ChatItemInterface from "../components/ChatItemInterface";
import { mockSignedSourceUrl } from "./mocks/responses";
import { renderWithProvider } from "./utils/renderWithProvider";
import { vi } from "vitest";
import { getAuthorizedHeaders } from "../utils/authUtils";


vi.mock("../utils/authUtils", () => ({
  getAuthorizedHeaders: vi.fn(),
}));

describe("ChatItemInterface Component", () => {
  const mockMessage: Message = {
    message: "Hello, World!",
    index: 0,
    type: MessageType.RESPONSE,
    sources: [{ source: "text_docs/doc1.pdf", page_number: 2 }],
    message_tokens: "2000"
  };

  test("renders source link correctly", async () => {
    renderWithProvider(<ChatItemInterface message={mockMessage} onScrollToElement={() => {}}/>);

    const button = await screen.findByLabelText("Source(s)");
    expect(button).toBeInTheDocument();

    // Simulate the button click to reveal the links
    fireEvent.click(button);
    
    await waitFor(() => {
      const linkButton = screen.getByRole("link", { name: /doc1.pdf/i });
      expect(linkButton).toBeInTheDocument();
      expect(linkButton).toHaveAttribute("href", mockSignedSourceUrl.url);
    });
  });

  test("displays loading spinner while fetching Polly presigned URL", async () => {
    (getAuthorizedHeaders as jest.Mock).mockResolvedValue({
      Authorization: 'Bearer mocked-token',
      'Content-Type': 'application/json',
    });
  
    renderWithProvider(<ChatItemInterface message={mockMessage} onScrollToElement={() => {}} />);
    
    const button = await screen.findByTestId("TTSButton")
    expect(button).toBeInTheDocument();

    // Simulate button click to start audio fetching
    fireEvent.click(button);
  
    // Assert that the loading spinner is visible
    expect(screen.getByRole("progressbar")).toBeInTheDocument();
  });
});