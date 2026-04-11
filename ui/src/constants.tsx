declare global {
  interface Window {
    globalConfig?: {
      apiHost?: string;
    };
  }
}

// Validate that required configuration is present
if (!window.globalConfig?.apiHost) {
  throw new Error('Missing required configuration: apiHost');
}

export const API_HOST = window.globalConfig.apiHost;
export const API_TOKEN = `${API_HOST}/private/token_usage_current_month`;
export const API_FEEDBACK = `${API_HOST}/private/feedback`;
export const API_TEXT_TO_SPEECH = `${API_HOST}/private/text_to_speech`;
export const API_USER_SESSIONS = `${API_HOST}/private/user_sessions`;

export const QUOTA_REACHED_MSG = "Your monthly token quota has been reached.";

export const SIDEBAR_WIDTH_PIXELS = 240;
