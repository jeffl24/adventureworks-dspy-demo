import { Box, Chip } from '@mui/material';
import CloseIcon from '@mui/icons-material/Close';
import { useEffect, useState } from 'react';

interface FileAttachmentListProps {
    files: File[];
    onRemoveFile: (index: number) => void;
}

const FileAttachmentList: React.FC<FileAttachmentListProps> = ({ files = [], onRemoveFile }) => {
    const [previews, setPreviews] = useState<string[]>([]);

    useEffect(() => {
        // Only try to create URLs if we're in a browser environment
        if (typeof window !== 'undefined') {
            const urls = files.map(file => URL.createObjectURL(file));
            setPreviews(urls);

            return () => {
                urls.forEach(url => URL.revokeObjectURL(url));
            };
        }
        return undefined;
    }, [files]);

    if (!files?.length) return null;

    return (
        <Box
            sx={{
                display: 'flex',
                flexWrap: 'wrap',
                gap: 1,
                padding: '8px 16px',
                position: 'absolute',
                bottom: '100%',
                left: 0,
                right: 0,
                zIndex: 1,
                marginBottom: '8px',
            }}
        >
            {files.map((file, index) => (
                <Chip
                    key={`${file.name}-${index}`}
                    label={file.name}
                    onDelete={(event) => {
                        event.stopPropagation();
                        onRemoveFile(index);
                    }}
                    deleteIcon={<CloseIcon />}
                    variant="outlined"
                    avatar={
                        previews[index] ? (
                            <Box
                                component="img"
                                src={previews[index]}
                                sx={{
                                    width: 24,
                                    height: 24,
                                    borderRadius: '50%',
                                    objectFit: 'cover',
                                }}
                            />
                        ) : undefined
                    }
                    sx={{
                        backgroundColor: 'primary.main',
                        borderColor: 'secondary.main',
                        height: 32,
                        '& .MuiChip-avatar': {
                            width: 24,
                            height: 24,
                            marginLeft: '5px',
                        },
                        '& .MuiChip-deleteIcon': {
                            color: 'text.primary',
                            '&:hover': {
                                color: 'error.main',
                            },
                        },
                    }}
                />
            ))}
        </Box>
    );
};

export default FileAttachmentList;