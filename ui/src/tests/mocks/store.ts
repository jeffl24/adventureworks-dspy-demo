import { NotificationType, Notification } from '../../redux/slices/notificationsSlice';

export const mockNotifications: Notification[] = [
  { id: '1', message: 'New message', clearable: true, type: NotificationType.INFO },
  { id: '2', message: 'Warning: Low balance', clearable: true, type: NotificationType.WARNING },
  { id: '3', message: 'Server down', clearable: false, type: NotificationType.ERROR },
];