import { useEffect, useRef, useState } from "react";
import { getAuthorizedHeaders } from "../utils/authUtils";
import { fetchData } from "../services/apiService";
import { API_TEXT_TO_SPEECH } from "../constants";
import { AppDispatch } from "../store";
import { useDispatch } from "react-redux";
import { addNotification, NotificationType } from "../redux/slices/notificationsSlice";

interface TTSResponse {
  audio_path: string;
}

const usePollyTTS = () => {
  const dispatch: AppDispatch = useDispatch();
  const [isLoading, setIsLoading] = useState(false);
  const [isPlaying, setIsPlaying] = useState(false);
  const [hasFinished, setHasFinished] = useState(false);
  const audioRef = useRef<HTMLAudioElement | null>(null);

  const requestPollyAudio = async (text: string) => {
    setIsLoading(true);
    setHasFinished(false);

    try {
      const headers = await getAuthorizedHeaders();
      
      const data: TTSResponse = await fetchData(API_TEXT_TO_SPEECH, {
        method: 'POST',
        headers,
        body: { response_text: text }
      });

      const presignedUrl = data.audio_path;

      if (presignedUrl) {
        // Set the audio source and play automatically
        if (audioRef.current) {
          audioRef.current.src = presignedUrl;
          audioRef.current.play();
          setIsPlaying(true);
        }
      }
    } catch (error) {
      const errMsg =
        error instanceof Error
          ? `Error fetching Polly URL: ${error.message}`
          : "An unknown error occurred fetching Polly URL.";

      // Add a warning notification for user
      dispatch(
        addNotification({
          message: errMsg,
          clearable: true,
          type: NotificationType.WARNING,
        })
      );
    } finally {
      setIsLoading(false);
    }
  };

  const stopPlayback = () => {
    const audioElement = audioRef.current;

    if (audioElement) {
      if (isPlaying) {
        audioElement.pause();
        setIsPlaying(false);
      }
    }
  }

  useEffect(() => {
    const audioElement = audioRef.current;

    if (audioElement) {
      const handlePlay = () => setIsPlaying(true);

      const handleEnded = () => {
        setIsPlaying(false);
        setHasFinished(true);
      };

      audioElement.addEventListener('play', handlePlay);
      audioElement.addEventListener('ended', handleEnded);

      // Cleanup event listeners on unmount
      return () => {
        audioElement.removeEventListener('play', handlePlay);
        audioElement.removeEventListener('ended', handleEnded);
      };
    }
  }, [audioRef.current]);

  return {
    requestPollyAudio,
    stopPlayback,
    isLoading,
    isPlaying,
    hasFinished,
    audioRef,
  };
};

export default usePollyTTS;