import { useState, useEffect, useCallback } from 'react';
import { fetchData } from '../services/apiService';
import { getAuthorizedHeaders } from '../utils/authUtils'

interface UseFetchResult<T> {
  data: T | null;
  loading: boolean;
  error: Error | null;
  refetch: () => void;
}

const useFetch = <T>(endpoint: string): UseFetchResult<T> => {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<Error | null>(null);

  const fetchAuthData = useCallback(async () => {
    setLoading(true);
    try {
      // Get authorized headers with both access and ID tokens
      const headers = await getAuthorizedHeaders();

      // Make API request with both tokens in headers
      const result = await fetchData<T>(endpoint, {
        method: "GET",
        headers,
      });
      setData(result);
      setError(null); // Clear error on success
    } catch (error) {
      setError(error as Error);
      setData(null); // Clear data on error
    } finally {
      setLoading(false);
    }
  }, [endpoint])

  useEffect(() => {
    fetchAuthData(); // Automatically fetch data on mount
  }, [fetchData]);

  return { data, loading, error, refetch: fetchAuthData };
};

export default useFetch;