import React, { useState, useEffect } from 'react';
import {
  Box,
  Card,
  CardContent,
  Typography,
  Button,
  TextField,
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
  IconButton,
} from '@mui/material';
import {
  CheckCircle as ApproveIcon,
  Cancel as RejectIcon,
  Delete as DeleteIcon,
  Edit as EditIcon,
} from '@mui/icons-material';
import { FactLearningQueueItem, QueueReviewData } from '../../types/factTypes';
import { getQueueItems, reviewQueueItem, deleteQueueItem } from '../../services/factService';
import { useNotification } from './hooks/useNotification';
import NotificationSnackbar from './components/NotificationSnackbar';

const FactLearningQueue: React.FC = () => {
  const [queueItems, setQueueItems] = useState<FactLearningQueueItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editText, setEditText] = useState('');
  const [reviewDialog, setReviewDialog] = useState<{
    open: boolean;
    item: FactLearningQueueItem | null;
    action: 'reject' | null;
  }>({
    open: false,
    item: null,
    action: null,
  });
  const [reviewNotes, setReviewNotes] = useState('');
  const [deleteConfirmId, setDeleteConfirmId] = useState<number | null>(null);
  const [isReviewing, setIsReviewing] = useState(false);
  const [isDeletingId, setIsDeletingId] = useState<number | null>(null);
  const { notification, showNotification, hideNotification } = useNotification();

  useEffect(() => {
    loadQueueItems();
  }, []);

  const loadQueueItems = async () => {
    try {
      setLoading(true);
      const items = await getQueueItems();
      setQueueItems(items);
    } catch (error) {
      showNotification('Failed to load queue items', 'error');
      console.error('Error loading queue items:', error);
    } finally {
      setLoading(false);
    }
  };

  const handleStartEdit = (item: FactLearningQueueItem) => {
    setEditingId(item.id);
    setEditText(item.fact_text);
  };

  const handleCancelEdit = () => {
    setEditingId(null);
    setEditText('');
  };

  const handleApprove = async (item: FactLearningQueueItem) => {
    try {
      setIsReviewing(true);
      const reviewData: QueueReviewData = {
        action: editingId === item.id && editText !== item.fact_text ? 'edit_and_approve' : 'approve',
        edited_fact_text: editingId === item.id ? editText.trim() : undefined,
      };

      const updatedItem = await reviewQueueItem(item.id, reviewData);
      
      // Update the item with the response from the API
      setQueueItems(queueItems.map(queueItem => 
        queueItem.id === item.id ? updatedItem : queueItem
      ));
      
      if (editingId === item.id) {
        setEditingId(null);
        setEditText('');
      }
      
      showNotification('Queue item approved successfully', 'success');
    } catch (error) {
      showNotification('Failed to approve queue item', 'error');
      console.error('Error approving queue item:', error);
    } finally {
      setIsReviewing(false);
    }
  };

  const openRejectDialog = (item: FactLearningQueueItem) => {
    setReviewDialog({ open: true, item, action: 'reject' });
  };

  const closeReviewDialog = () => {
    setReviewDialog({ open: false, item: null, action: null });
    setReviewNotes('');
  };

  const handleReject = async () => {
    if (!reviewDialog.item) return;

    try {
      setIsReviewing(true);
      const reviewData: QueueReviewData = {
        action: 'reject',
        review_notes: reviewNotes.trim() || undefined,
      };

      const updatedItem = await reviewQueueItem(reviewDialog.item.id, reviewData);
      
      // Update the item with the response from the API
      setQueueItems(queueItems.map(item => 
        item.id === reviewDialog.item!.id ? updatedItem : item
      ));
      
      closeReviewDialog();
      showNotification('Queue item rejected successfully', 'success');
    } catch (error) {
      showNotification('Failed to reject queue item', 'error');
      console.error('Error rejecting queue item:', error);
    } finally {
      setIsReviewing(false);
    }
  };

  const handleDeleteQueueItem = async (id: number) => {
    try {
      setIsDeletingId(id);
      await deleteQueueItem(id);
      setQueueItems(queueItems.filter(item => item.id !== id));
      setDeleteConfirmId(null);
      showNotification('Queue item deleted successfully', 'success');
    } catch (error) {
      showNotification('Failed to delete queue item', 'error');
      console.error('Error deleting queue item:', error);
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

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'pending': return 'warning';
      case 'approved': return 'success';
      case 'rejected': return 'error';
      default: return 'default';
    }
  };


  if (loading) {
    return (
      <Box sx={{ display: 'flex', justifyContent: 'center', alignItems: 'center', height: '50vh' }}>
        <CircularProgress />
      </Box>
    );
  }

  const pendingItems = queueItems.filter(item => item.status === 'pending');
  const reviewedItems = queueItems.filter(item => item.status !== 'pending');

  return (
    <Box>
      {/* Header */}
      <Box sx={{ mb: 3 }}>
        <Typography variant="h5" sx={{ fontWeight: 600, mb: 1 }}>
          Fact Learning Queue
        </Typography>
        <Typography variant="body2" color="text.secondary">
          Review automatically detected facts from chat sessions
        </Typography>
      </Box>

      {/* Stats */}
      <Box sx={{ display: 'flex', gap: 2, mb: 3 }}>
        <Chip
          label={`${pendingItems.length} Pending Review`}
          color="warning"
          variant="outlined"
          sx={{ fontWeight: 500 }}
        />
        <Chip
          label={`${reviewedItems.length} Reviewed`}
          color="primary"
          variant="outlined"
          sx={{ fontWeight: 500 }}
        />
      </Box>

      {/* Pending Items */}
      {pendingItems.length > 0 && (
        <Box sx={{ mb: 4 }}>
          <Typography variant="h6" sx={{ mb: 2, fontWeight: 600 }}>
            Pending Review
          </Typography>
          <Card elevation={2}>
            <CardContent sx={{ p: 0 }}>
              <List sx={{ p: 0 }}>
                {pendingItems.map((item, index) => (
                  <React.Fragment key={item.id}>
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
                        sx={{ pr: 15 }}
                        primary={
                          editingId === item.id ? (
                            <TextField
                              fullWidth
                              value={editText}
                              onChange={(e) => setEditText(e.target.value)}
                              onKeyDown={(e) => {
                                if (e.key === 'Enter' && !e.shiftKey) {
                                  e.preventDefault();
                                  handleApprove(item);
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
                              {item.fact_text}
                            </Typography>
                          )
                        }
                        secondary={
                          <span style={{ marginTop: '4px', display: 'flex', alignItems: 'center', gap: '8px' }}>
                            <Typography variant="caption" color="text.secondary" component="span">
                              Detected: {formatDate(item.created_at)}
                            </Typography>
                            <Chip
                              label={item.status}
                              color={getStatusColor(item.status) as any}
                              size="small"
                              sx={{ textTransform: 'capitalize' }}
                            />
                          </span>
                        }
                      />
                      <ListItemSecondaryAction>
                        {editingId === item.id ? (
                          <Box sx={{ display: 'flex', gap: 1 }}>
                            <IconButton
                              size="small"
                              onClick={() => handleApprove(item)}
                              color="primary"
                              disabled={!editText.trim() || isReviewing}
                            >
                              {isReviewing ? <CircularProgress size={16} /> : <ApproveIcon />}
                            </IconButton>
                            <IconButton 
                              size="small" 
                              onClick={handleCancelEdit}
                              disabled={isReviewing}
                            >
                              <RejectIcon />
                            </IconButton>
                          </Box>
                        ) : (
                          <Box sx={{ display: 'flex', gap: 1 }}>
                            <IconButton
                              size="small"
                              onClick={() => handleStartEdit(item)}
                              color="primary"
                              disabled={isDeletingId === item.id}
                            >
                              <EditIcon />
                            </IconButton>
                            <IconButton
                              size="small"
                              onClick={() => handleApprove(item)}
                              color="success"
                              disabled={isDeletingId === item.id}
                            >
                              <ApproveIcon />
                            </IconButton>
                            <IconButton
                              size="small"
                              onClick={() => openRejectDialog(item)}
                              color="error"
                              disabled={isDeletingId === item.id}
                            >
                              <RejectIcon />
                            </IconButton>
                          </Box>
                        )}
                      </ListItemSecondaryAction>
                    </ListItem>
                    {index < pendingItems.length - 1 && <Divider />}
                  </React.Fragment>
                ))}
              </List>
            </CardContent>
          </Card>
        </Box>
      )}

      {/* Reviewed Items */}
      {reviewedItems.length > 0 && (
        <Box>
          <Typography variant="h6" sx={{ mb: 2, fontWeight: 600 }}>
            Reviewed Items
          </Typography>
          <Card elevation={2}>
            <CardContent sx={{ p: 0 }}>
              <List sx={{ p: 0 }}>
                {reviewedItems.map((item, index) => (
                  <React.Fragment key={item.id}>
                    <ListItem sx={{ py: 2, px: 3 }}>
                      <ListItemText
                        sx={{ pr: 10 }}
                        primary={
                          <Box sx={{ display: 'flex', alignItems: 'center', gap: 2 }}>
                            <Typography variant="body1" sx={{ fontWeight: 500 }}>
                              {item.fact_text}
                            </Typography>
                            <Chip
                              label={item.status}
                              color={getStatusColor(item.status) as any}
                              size="small"
                              sx={{ textTransform: 'capitalize' }}
                            />
                          </Box>
                        }
                        secondary={
                          <Box sx={{ mt: 1 }}>
                            <Typography variant="caption" color="text.secondary">
                              Reviewed: {item.reviewed_at ? formatDate(item.reviewed_at) : 'N/A'}
                            </Typography>
                            {item.review_notes && (
                              <Typography variant="body2" sx={{ mt: 1, fontStyle: 'italic' }}>
                                Notes: {item.review_notes}
                              </Typography>
                            )}
                          </Box>
                        }
                      />
                      <ListItemSecondaryAction>
                        <IconButton
                          size="small"
                          onClick={() => setDeleteConfirmId(item.id)}
                          color="error"
                        >
                          <DeleteIcon />
                        </IconButton>
                      </ListItemSecondaryAction>
                    </ListItem>
                    {index < reviewedItems.length - 1 && <Divider />}
                  </React.Fragment>
                ))}
              </List>
            </CardContent>
          </Card>
        </Box>
      )}

      {/* Empty State */}
      {queueItems.length === 0 && (
        <Card elevation={2}>
          <CardContent sx={{ p: 4, textAlign: 'center' }}>
            <Typography variant="h6" color="text.secondary" gutterBottom>
              No queue items found
            </Typography>
            <Typography variant="body2" color="text.secondary">
              Queue items will appear here when facts are automatically detected from chat sessions
            </Typography>
          </CardContent>
        </Card>
      )}

      {/* Reject Dialog */}
      <Dialog
        open={reviewDialog.open}
        onClose={closeReviewDialog}
        maxWidth="md"
        fullWidth
      >
        <DialogTitle>Reject Queue Item</DialogTitle>
        <DialogContent>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
            Are you sure you want to reject this queue item? The detected fact will not be added to the system.
          </Typography>
          
          <TextField
            fullWidth
            multiline
            rows={3}
            label="Review Notes (Optional)"
            value={reviewNotes}
            onChange={(e) => setReviewNotes(e.target.value)}
            variant="outlined"
            margin="normal"
            placeholder="Add any notes about your rejection decision..."
          />
        </DialogContent>
        <DialogActions>
          <Button 
            onClick={closeReviewDialog}
            disabled={isReviewing}
          >
            Cancel
          </Button>
          <Button
            onClick={handleReject}
            variant="contained"
            color="error"
            disabled={isReviewing}
            startIcon={isReviewing ? <CircularProgress size={16} /> : undefined}
          >
            {isReviewing ? 'Rejecting...' : 'Reject'}
          </Button>
        </DialogActions>
      </Dialog>

      {/* Delete Confirmation Dialog */}
      <Dialog
        open={deleteConfirmId !== null}
        onClose={() => isDeletingId ? undefined : setDeleteConfirmId(null)}
        maxWidth="sm"
      >
        <DialogTitle>Confirm Delete</DialogTitle>
        <DialogContent>
          <Typography>
            Are you sure you want to delete this queue item? This action cannot be undone.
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
            onClick={() => deleteConfirmId && handleDeleteQueueItem(deleteConfirmId)}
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

export default FactLearningQueue;
