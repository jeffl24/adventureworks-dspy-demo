import ReactMarkdown from "react-markdown";
import remarkGfm from 'remark-gfm'
import { Tooltip, Typography, useTheme } from "@mui/material";
import CodeBox from "./CodeBox";

// Utility function to filter out ref from props
const filterRef = ({ ref, ...props }: any) => props;

/**
 * Preprocess markdown to convert inline citations [1], [2], etc.
 * into specially formatted links that we can style as superscript.
 *
 * Converts: "This is a fact [1] and another [2]."
 * To: "This is a fact [^1^](#citation-1) and another [^2^](#citation-2)."
 */
const preprocessCitations = (markdown: string): string => {
  // Match citation patterns like [1], [2], [10], etc.
  // But NOT markdown links like [text](url) or [text][ref]
  // We look for [number] that's NOT followed by ( or [
  const citationPattern = /\[(\d+)\](?!\(|\[)/g;

  return markdown.replace(citationPattern, (_match, num) => {
    // Convert to a link that can be styled
    return `[^${num}^](#citation-${num})`;
  });
};

// Custom component to render Markdown using MUI Typography
const MarkdownTypography = ({ markdown }: { markdown: string }) => {
  const theme = useTheme();

  // Preprocess citations before rendering
  const processedMarkdown = preprocessCitations(markdown);

  return (
    <ReactMarkdown
      remarkPlugins={[remarkGfm]}
      components={{
        h1: ({ node, ...props }) => (
          <Typography
            variant="h4"
            component="h1"
            gutterBottom
            {...filterRef(props)}
          />
        ),
        h2: ({ node, ...props }) => (
          <Typography
            variant="h5"
            component="h2"
            gutterBottom
            {...filterRef(props)}
          />
        ),
        h3: ({ node, ...props }) => (
          <Typography
            variant="h6"
            component="h3"
            gutterBottom
            {...filterRef(props)}
          />
        ),
        p: ({ node, ...props }) => (
          <Typography
            variant="body1"
            component="p"
            paragraph
            {...filterRef(props)}
          />
        ),
        strong: ({ node, ...props }) => (
          <Typography
            variant="body1"
            component="strong"
            {...filterRef(props)}
          />
        ),
        em: ({ node, ...props }) => (
          <Typography variant="body1" component="em" {...filterRef(props)} />
        ),
        a: ({ node, href, children, ...props }) => {
          // Check if this is a citation link (has #citation- prefix)
          const isCitationLink = href?.startsWith('#citation-');

          if (isCitationLink) {
            // Extract citation number from the children (which will be like "^1^")
            const childText = String(children);
            const citationNum = childText.replace(/\^/g, '');

            return (
              <Tooltip title={`Jump to reference [${citationNum}]`} arrow>
                <Typography
                  variant="body1"
                  component="a"
                  href={href}
                  sx={{
                    color: theme.palette.primary.main,
                    textDecoration: 'none',
                    fontSize: '0.75em',
                    verticalAlign: 'super',
                    fontWeight: 600,
                    padding: '0 2px',
                    borderRadius: '2px',
                    backgroundColor: theme.palette.action.hover,
                    '&:hover': {
                      backgroundColor: theme.palette.primary.light,
                      color: theme.palette.primary.contrastText,
                    },
                    cursor: 'pointer',
                  }}
                  {...filterRef(props)}
                >
                  [{citationNum}]
                </Typography>
              </Tooltip>
            );
          }

          // Regular link
          return (
            <Typography
              variant="body1"
              component="a"
              href={href}
              target="_blank"
              rel="noopener noreferrer"
              sx={{
                color: theme.palette.primary.main,
                textDecoration: 'none',
                '&:hover': {
                  textDecoration: 'underline',
                },
              }}
              {...filterRef(props)}
            >
              {children}
            </Typography>
          );
        },
        li: ({ node, ...props }) => (
          <Typography variant="body1" component="li" {...filterRef(props)} />
        ),
        code: ({ node, className, children, ...props }) => {
          // Detect if the code block is inline by checking if it's wrapped in <pre> or not
          const isInline = !className;

          const match = /language-(\w+)/.exec(className || ""); // Extract language name
          const language = match ? match[1] : "text"; // Default to 'text' if no language specified

          if (isInline) {
            // Inline code
            return (
              <Typography
                component="span"
                sx={{
                  fontFamily: "monospace",
                  padding: "2px 4px",
                  borderRadius: "4px",
                }}
                {...filterRef(props)}
              >
                {children}
              </Typography>
            );
          }

          // Block code
          return <CodeBox language={language} children={children} />;
        },
        pre: ({ node, ...props }) => <>{props.children}</>, // Handled by `code` block
      }}
    >
      {processedMarkdown}
    </ReactMarkdown>
  );
};

export default MarkdownTypography;
