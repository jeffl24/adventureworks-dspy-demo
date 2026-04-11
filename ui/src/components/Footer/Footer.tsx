import { StyledFooter } from "./Footer.styles";

interface FooterInputProps {
  open: boolean;
}

const Footer: React.FC<FooterInputProps> = ({ open }) => {
  return (
    <StyledFooter
      open={open}
      sx={{
        backgroundColor: 'background.default',
        zIndex: 2, // Ensure footer stays above other content
        height: '40px',
      }}
    >
    </StyledFooter>
  );
};

export default Footer;