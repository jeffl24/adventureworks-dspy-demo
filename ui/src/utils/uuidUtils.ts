/**
 * Generates a UUID v4 string.
 * Uses the Web Crypto API if available, otherwise falls back to a manual implementation.
 * @returns A UUID v4 string
 */
export function generateUUID(): string {
  // Try to use the Web Crypto API if available
  if (typeof window !== 'undefined' && window.crypto && window.crypto.randomUUID) {
    return window.crypto.randomUUID();
  }

  // Fallback: Manual UUID v4 generation
  // Generate random hex values
  const getRandomValues = (size: number): Uint8Array => {
    const array = new Uint8Array(size);
    if (typeof window !== 'undefined' && window.crypto && window.crypto.getRandomValues) {
      window.crypto.getRandomValues(array);
    } else {
      // Last resort: use Math.random (less secure but works everywhere)
      for (let i = 0; i < size; i++) {
        array[i] = Math.floor(Math.random() * 256);
      }
    }
    return array;
  };

  // UUID v4 format: xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx
  // where x is any hexadecimal digit and y is one of 8, 9, A, or B
  const randomValues = getRandomValues(16);
  
  // Set version (4) and variant bits
  randomValues[6] = (randomValues[6] & 0x0f) | 0x40; // Version 4
  randomValues[8] = (randomValues[8] & 0x3f) | 0x80; // Variant bits (10xxxxxx)
  
  // Convert to hex string and format
  const hex = Array.from(randomValues, byte => byte.toString(16).padStart(2, '0')).join('');
  
  return [
    hex.slice(0, 8),
    hex.slice(8, 12),
    hex.slice(12, 16),
    hex.slice(16, 20),
    hex.slice(20, 32)
  ].join('-');
}

