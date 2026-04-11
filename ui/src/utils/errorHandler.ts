export const handleThunkError = (error: unknown) => {
  // Type guard to check if error is an instance of Error
  if (error instanceof Error) {
    return {
      message: error.message || 'An unknown error occurred',
      status: 500, // Fallback status
    };
  }

  // Handle other types of errors (e.g., HTTP errors with response)
  if (typeof error === 'object' && error !== null && 'response' in error) {
    const httpError = error as { response: { status: number } };
    return {
      message: 'An error occurred with the request',
      status: httpError.response?.status || 500,
    };
  }

  // Fallback for unknown error types
  return {
    message: 'An unknown error occurred',
    status: 500,
  };
};