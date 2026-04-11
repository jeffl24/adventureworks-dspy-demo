import { Source } from '../types';

const formatSource = (source: Source): string => {
  return source.source?.split("/").pop() || "";
};

export default formatSource;