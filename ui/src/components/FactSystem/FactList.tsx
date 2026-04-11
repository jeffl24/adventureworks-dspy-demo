import React, { useState, useEffect, useRef } from 'react';
import {
  Box,
  Card,
  CardContent,
  Typography,
  Button,
  TextField,
  IconButton,
  List,
  ListItem,
  ListItemText,
  ListItemSecondaryAction,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  Chip,
  Divider,
  CircularProgress,
  InputAdornment,
} from '@mui/material';
import {
  Edit as EditIcon,
  Delete as DeleteIcon,
  Save as SaveIcon,
  Cancel as CancelIcon,
  Send as SendIcon,
} from '@mui/icons-material';
import { AtomicFact } from '../../types/factTypes';
import { getFacts, createFact, updateFact, deleteFact } from '../../services/factService';
import { useNotification } from './hooks/useNotification';
import NotificationSnackbar from './components/NotificationSnackbar';

const FactList: React.FC = () => {
  const [facts, setFacts] = useState<AtomicFact[]>([]);
  const [loading, setLoading] = useState(true);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editText, setEditText] = useState('');
  const [newFactText, setNewFactText] = useState('');
  const [deleteConfirmId, setDeleteConfirmId] = useState<number | null>(null);
  const [isCreating, setIsCreating] = useState(false);
  const [isUpdating, setIsUpdating] = useState(false);
  const [isDeletingId, setIsDeletingId] = useState<number | null>(null);
  const { notification, showNotification, hideNotification } = useNotification();
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    loadFacts();
  }, []);

  const loadFacts = async () => {
    try {
      setLoading(true);
      const factsData = await getFacts();
      setFacts(factsData);
    } catch (error) {
      showNotification('Failed to load facts', 'error');
      console.error('Error loading facts:', error);
    } finally {
      setLoading(false);
    }
  };

  const handleStartEdit = (fact: AtomicFact) => {
    setEditingId(fact.id);
    setEditText(fact.fact_text);
  };

  const handleCancelEdit = () => {
    setEditingId(null);
    setEditText('');
  };

  const handleSaveEdit = async () => {
    if (!editingId || !editText.trim()) return;

    try {
      setIsUpdating(true);
      const updatedFact = await updateFact(editingId, { fact_text: editText.trim() });
      setFacts(facts.map(f => f.id === editingId ? updatedFact : f));
      setEditingId(null);
      setEditText('');
      showNotification('Fact updated successfully', 'success');
    } catch (error) {
      showNotification('Failed to update fact', 'error');
      console.error('Error updating fact:', error);
    } finally {
      setIsUpdating(false);
    }
  };

  const handleAddFact = async () => {
    if (!newFactText.trim()) return;

    try {
      setIsCreating(true);
      const newFact = await createFact({ fact_text: newFactText.trim() });
      setFacts([newFact, ...facts]);
      setNewFactText('');
      showNotification('Fact added successfully', 'success');
    } catch (error) {
      showNotification('Failed to add fact', 'error');
      console.error('Error adding fact:', error);
    } finally {
      setIsCreating(false);
    }
  };

  // Refocus input after creating state changes
  useEffect(() => {
    if (!isCreating && newFactText === '') {
      inputRef.current?.focus();
    }
  }, [isCreating, newFactText]);

  const handleKeyPress = (event: React.KeyboardEvent) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      handleAddFact();
    } else if (event.key === 'Escape') {
      setNewFactText('');
    }
  };

  const handleDeleteFact = async (id: number) => {
    try {
      setIsDeletingId(id);
      await deleteFact(id);
      setFacts(facts.filter(f => f.id !== id));
      setDeleteConfirmId(null);
      showNotification('Fact deleted successfully', 'success');
    } catch (error) {
      showNotification('Failed to delete fact', 'error');
      console.error('Error deleting fact:', error);
    } finally {
      setIsDeletingId(null);
    }
  };

  const formatDate = (dateString: string) => {
    return new Date(dateString).toLocaleDateString('en-US', {
      year: 'numeric',
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    });
  };

  const parseFactSource = (source?: string) => {
    // TODO: we should actually pass this data in a structured way
    if (!source) return { type: 'unknown', creator: null, sessionId: null };
    
    if (source.includes('Manual entry by')) {
      const creator = source.replace('Manual entry by ', '');
      return { type: 'manual', creator, sessionId: null };
    }
    
    if (source.includes('Learning queue')) {
      const sessionMatch = source.match(/session: ([^,)]+)/);
      const sessionId = sessionMatch ? sessionMatch[1] : null;
      const isEdited = source.includes('edited');
      
      if (isEdited) {
        return { type: 'auto_edited', creator: null, sessionId };
      } else {
        return { type: 'auto_detected', creator: null, sessionId };
      }
    }
    
    return { type: 'unknown', creator: null, sessionId: null };
  };

  const getSourceChip = (source?: string) => {
    const parsed = parseFactSource(source);
    
    switch (parsed.type) {
      case 'manual':
        return {
          label: 'Manual',
          color: 'primary' as const,
          variant: 'outlined' as const
        };
      case 'auto_detected':
        return {
          label: 'Learned',
          color: 'primary' as const,
          variant: 'outlined' as const
        };
      case 'auto_edited':
        return {
          label: 'Learned (edited)',
          color: 'primary' as const,
          variant: 'outlined' as const
        };
      case 'auto_post_edited':
        return {
          label: 'Learned (post-edited)',
          color: 'primary' as const,
          variant: 'outlined' as const
        };
      default:
        return {
          label: 'Unknown source',
          color: 'primary' as const,
          variant: 'outlined' as const
        };
    }
  };

  if (loading) {
    return (
      <Box sx={{ display: 'flex', justifyContent: 'center', alignItems: 'center', height: '50vh' }}>
        <CircularProgress />
      </Box>
    );
  }

  return (
    <Box>
      {/* Header */}
      <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', mb: 3 }}>
        <Typography variant="h5" sx={{ fontWeight: 600 }}>
          Atomic Facts
        </Typography>
      </Box>

      {/* Inline Add Fact Form */}
      <Card elevation={1} sx={{ mb: 3 }}>
        <CardContent sx={{ p: 2 }}>
          <TextField
            fullWidth
            inputRef={inputRef}
            value={newFactText}
            onChange={(e) => setNewFactText(e.target.value)}
            onKeyDown={handleKeyPress}
            placeholder="Enter a concise atomic fact..."
            variant="outlined"
            size="small"
            disabled={isCreating}
            InputProps={{
              endAdornment: (
                <InputAdornment position="end">
                  <IconButton
                    size="small"
                    onClick={handleAddFact}
                    color="primary"
                    disabled={!newFactText.trim() || isCreating}
                  >
                    {isCreating ? <CircularProgress size={16} /> : <SendIcon />}
                  </IconButton>
                </InputAdornment>
              ),
            }}
          />
          <Typography variant="caption" color="text.secondary" sx={{ mt: 1, display: 'block' }}>
            Press Enter to submit • {facts.length} facts total
          </Typography>
        </CardContent>
      </Card>

      {/* Facts List */}
      <Card elevation={2}>
        <CardContent sx={{ p: 0 }}>
          {facts.length === 0 ? (
            <Box sx={{ p: 4, textAlign: 'center' }}>
              <Typography variant="h6" color="text.secondary" gutterBottom>
                No facts found
              </Typography>
              <Typography variant="body2" color="text.secondary">
                Add your first fact to get started
              </Typography>
            </Box>
          ) : (
            <List sx={{ p: 0 }}>
              {facts.map((fact, index) => (
                <React.Fragment key={fact.id}>
                  <ListItem
                    sx={{
                      py: 2,
                      px: 3,
                      '&:hover': {
                        backgroundColor: 'rgba(0, 0, 0, 0.02)',
                      },
                    }}
                  >
                    <ListItemText
                      sx={{ pr: 10 }}
                      primary={
                        editingId === fact.id ? (
                          <TextField
                            fullWidth
                            value={editText}
                            onChange={(e) => setEditText(e.target.value)}
                            onKeyDown={(e) => {
                              if (e.key === 'Enter' && !e.shiftKey) {
                                e.preventDefault();
                                handleSaveEdit();
                              } else if (e.key === 'Escape') {
                                handleCancelEdit();
                              }
                            }}
                            variant="outlined"
                            size="small"
                            autoFocus
                          />
                        ) : (
                          <Typography variant="body1" sx={{ fontWeight: 500 }}>
                            {fact.fact_text}
                          </Typography>
                        )
                      }
                      secondary={
                        <Box sx={{ mt: 0.5, display: 'flex', flexDirection: 'column', gap: 0.5 }}>
                          <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, flexWrap: 'wrap' }}>
                            <Typography variant="caption" color="text.secondary" component="span">
                              Created: {formatDate(fact.created_at)}
                            </Typography>
                            {fact.source && (() => {
                              const chipProps = getSourceChip(fact.source);
                              const parsed = parseFactSource(fact.source);
                              return (
                                <>
                                  <Chip
                                    label={chipProps.label}
                                    size="small"
                                    variant={chipProps.variant}
                                    color={chipProps.color}
                                    sx={{ fontSize: '0.7rem', height: 20 }}
                                  />
                                  {parsed.sessionId && (
                                    <Chip
                                      label={`Session: ${parsed.sessionId.slice(0, 8)}...`}
                                      size="small"
                                      variant="outlined"
                                      sx={{ fontSize: '0.65rem', height: 18 }}
                                    />
                                  )}
                                </>
                              );
                            })()}
                          </Box>
                          {fact.source && (() => {
                            const parsed = parseFactSource(fact.source);
                            return (
                              <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, flexWrap: 'wrap' }}>
                                {parsed.creator && (
                                  <Typography variant="caption" color="text.secondary" component="span">
                                    By: {parsed.creator}
                                  </Typography>
                                )}
                                {!fact.is_active && (
                                  <Chip
                                    label="Inactive"
                                    size="small"
                                    variant="outlined"
                                    color="error"
                                    sx={{ fontSize: '0.65rem', height: 18 }}
                                  />
                                )}
                              </Box>
                            );
                          })()}
                        </Box>
                      }
                    />
                    <ListItemSecondaryAction>
                      {editingId === fact.id ? (
                        <Box sx={{ display: 'flex', gap: 1 }}>
                          <IconButton
                            size="small"
                            onClick={handleSaveEdit}
                            color="primary"
                            disabled={!editText.trim() || isUpdating}
                          >
                            {isUpdating ? <CircularProgress size={16} /> : <SaveIcon />}
                          </IconButton>
                          <IconButton 
                            size="small" 
                            onClick={handleCancelEdit}
                            disabled={isUpdating}
                          >
                            <CancelIcon />
                          </IconButton>
                        </Box>
                      ) : (
                        <Box sx={{ display: 'flex', gap: 1 }}>
                          <IconButton
                            size="small"
                            onClick={() => handleStartEdit(fact)}
                            color="primary"
                            disabled={isDeletingId === fact.id}
                          >
                            <EditIcon />
                          </IconButton>
                          <IconButton
                            size="small"
                            onClick={() => setDeleteConfirmId(fact.id)}
                            color="error"
                            disabled={isDeletingId === fact.id}
                          >
                            {isDeletingId === fact.id ? <CircularProgress size={16} /> : <DeleteIcon />}
                          </IconButton>
                        </Box>
                      )}
                    </ListItemSecondaryAction>
                  </ListItem>
                  {index < facts.length - 1 && <Divider />}
                </React.Fragment>
              ))}
            </List>
          )}
        </CardContent>
      </Card>


      {/* Delete Confirmation Dialog */}
      <Dialog
        open={deleteConfirmId !== null}
        onClose={() => isDeletingId ? undefined : setDeleteConfirmId(null)}
        maxWidth="sm"
      >
        <DialogTitle>Confirm Delete</DialogTitle>
        <DialogContent>
          <Typography>
            Are you sure you want to delete this fact? This action cannot be undone.
          </Typography>
        </DialogContent>
        <DialogActions>
          <Button 
            onClick={() => setDeleteConfirmId(null)}
            disabled={isDeletingId !== null}
          >
            Cancel
          </Button>
          <Button
            onClick={() => deleteConfirmId && handleDeleteFact(deleteConfirmId)}
            color="error"
            variant="contained"
            disabled={isDeletingId !== null}
            startIcon={isDeletingId === deleteConfirmId ? <CircularProgress size={16} /> : undefined}
          >
            {isDeletingId === deleteConfirmId ? 'Deleting...' : 'Delete'}
          </Button>
        </DialogActions>
      </Dialog>

      {/* Notification */}
      <NotificationSnackbar
        open={notification.open}
        message={notification.message}
        severity={notification.severity}
        onClose={hideNotification}
      />
    </Box>
  );
};

export default FactList;
