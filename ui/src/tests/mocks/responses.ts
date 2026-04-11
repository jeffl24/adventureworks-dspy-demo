interface SignedSourceUrlResponse {
  file: string;
  url: string;
}

interface SignedPollyUrlResponse {
  audio_path: string;
}

export const mockSignedSourceUrl: SignedSourceUrlResponse = {
  file: "text_doc/doc1.pdf",
  url: "https://example.com/text_doc/doc1.pdf"
}

export const mockPollySignedURL: SignedPollyUrlResponse = {
  audio_path: "https://polly.us-east-1.amazonaws.com/v1/speech?Text=mockText"
}