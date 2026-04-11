interface RequestOptions {
  method?: string;
  headers?: Record<string, string>;
  body?: any;
}

export const fetchData = async <T>(
  endpoint: string,
  options: RequestOptions = {}
): Promise<T> => {
  const response = await fetch(endpoint, {
    method: options.method || 'GET',
    headers: {
      'Content-Type': 'application/json',
      ...options.headers, // Merge with custom headers (e.g., JWT)
    },
    body: options.body ? JSON.stringify(options.body) : undefined,
  });

  if (!response.ok) {
    throw new Error(`Network response was not ok. Status: ${response.status}`);
  }

  const data: T = await response.json();
  return data;
};

export const deleteData = async (
  endpoint: string,
  options: RequestOptions = {}
): Promise<void> => {
  const response = await fetch(endpoint, {
    method: "DELETE",
    headers: {
      "Content-Type": "application/json",
      ...options.headers, // Merge with any custom headers (e.g., JWT tokens)
    },
  });

  // If not 204, throw an error indicating failure
  if (response.status !== 204)
    throw new Error(`Failed to delete resource. Status: ${response.status}`);
};