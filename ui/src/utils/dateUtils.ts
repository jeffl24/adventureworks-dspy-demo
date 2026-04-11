/**
 * Date utility functions for handling timezone conversions and formatting
 */

/**
 * Converts a UTC timestamp string to the user's local timezone and formats it
 * @param dateString - UTC timestamp string (ISO format or any valid date string)
 * @param options - Intl.DateTimeFormatOptions for customizing the output format
 * @returns Formatted date string in user's local timezone, or null if invalid
 */
export const formatDateTimeInUserTimezone = (
  dateString: string,
  options?: Intl.DateTimeFormatOptions
): string | null => {
  if (!dateString) return null;
  
  try {
    // Normalize the date string to ensure it's properly treated as UTC
    let normalizedDateString = dateString.trim();
    
    // If the date string doesn't have timezone information, assume it's UTC
    if (!normalizedDateString.includes('Z') && !normalizedDateString.includes('+') && !normalizedDateString.includes('-', 10)) {
      // Replace space with 'T' if needed for ISO format, and add 'Z' for UTC
      normalizedDateString = normalizedDateString.replace(' ', 'T');
      if (!normalizedDateString.endsWith('Z')) {
        normalizedDateString += 'Z';
      }
    }
    
    // Create Date object from the normalized string
    const date = new Date(normalizedDateString);
    
    // Check if the date is valid
    if (isNaN(date.getTime())) {
      return null;
    }
    
    // Default formatting options that show both date and time
    const defaultOptions: Intl.DateTimeFormatOptions = {
      year: 'numeric',
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
      timeZoneName: 'short'
    };
    
    // Use Intl.DateTimeFormat for proper locale and timezone handling
    const formatOptions = { ...defaultOptions, ...options };
    return new Intl.DateTimeFormat(undefined, formatOptions).format(date);
    
  } catch (error) {
    console.error('Error formatting date:', error, 'Input:', dateString);
    return null;
  }
};

/**
 * Converts a UTC timestamp to user's local timezone with a compact format
 * @param dateString - UTC timestamp string
 * @returns Formatted date string without timezone abbreviation, or null if invalid
 */
export const formatDateTimeCompact = (dateString: string): string | null => {
  return formatDateTimeInUserTimezone(dateString, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit'
  });
};

/**
 * Gets the user's current timezone
 * @returns The user's timezone identifier (e.g., "America/New_York")
 */
export const getUserTimezone = (): string => {
  return Intl.DateTimeFormat().resolvedOptions().timeZone;
};

/**
 * Checks if a date string represents a valid date
 * @param dateString - Date string to validate
 * @returns True if the date string is valid, false otherwise
 */
export const isValidDateString = (dateString: string): boolean => {
  if (!dateString) return false;
  
  try {
    // Use the same normalization logic as formatDateTimeInUserTimezone
    let normalizedDateString = dateString.trim();
    
    // If the date string doesn't have timezone information, assume it's UTC
    if (!normalizedDateString.includes('Z') && !normalizedDateString.includes('+') && !normalizedDateString.includes('-', 10)) {
      // Replace space with 'T' if needed for ISO format, and add 'Z' for UTC
      normalizedDateString = normalizedDateString.replace(' ', 'T');
      if (!normalizedDateString.endsWith('Z')) {
        normalizedDateString += 'Z';
      }
    }
    
    const date = new Date(normalizedDateString);
    return !isNaN(date.getTime());
  } catch (error) {
    return false;
  }
};
