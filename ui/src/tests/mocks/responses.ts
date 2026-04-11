interface SignedPollyUrlResponse {
  audio_path: string;
}

export const mockPollySignedURL: SignedPollyUrlResponse = {
  audio_path: "https://polly.us-east-1.amazonaws.com/v1/speech?Text=mockText"
}