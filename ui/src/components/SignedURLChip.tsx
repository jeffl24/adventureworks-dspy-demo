import { Chip } from "@mui/material";
import { Source } from "../types";
import formatSource from "../utils/formatSource";

interface SignedUrlProps {
  source: Source;
}

// In the AdventureWorks demo the knowledge base is plain markdown served
// directly out of the API container, so we no longer generate per-file
// signed URLs. Render a read-only chip with the formatted source name
// instead of a clickable download link.
const SignedUrlChip: React.FC<SignedUrlProps> = ({ source }) => {
  const label = `${formatSource(source)}${
    source.page_number ? ` ---- (Page: ${source.page_number})` : ""
  }`;

  return (
    <Chip
      label={label}
      size="small"
      color="secondary"
      sx={{
        marginRight: "8px",
        marginBottom: "8px",
      }}
    />
  );
};

export default SignedUrlChip;
