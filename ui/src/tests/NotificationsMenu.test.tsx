import { vi } from 'vitest';
import NotificationsMenu from '../components/NotificationsMenu';
import { screen, fireEvent } from '@testing-library/react';
import { mockNotifications } from './mocks/store';
import { renderWithProvider } from './utils/renderWithProvider';

describe("NotificationsMenu", () => {
  it('renders notifications and badge count correctly', () => {
    renderWithProvider(<NotificationsMenu />, { notifications: { notifications: mockNotifications }});

    // Simulate clicking the notifications menu button
    const button = screen.getByRole('button', { name: /notifications/i });
    fireEvent.click(button);

    // Verify the notification messages are rendered
    expect(screen.getByText('New message')).toBeInTheDocument();
    expect(screen.getByText('Warning: Low balance')).toBeInTheDocument();
    expect(screen.getByText('Server down')).toBeInTheDocument();

    // Verify badge shows correct number of notifications
    expect(screen.getByText('3')).toBeInTheDocument();
  });

  it('handles clear individual notification action', () => {
    const { store } = renderWithProvider(<NotificationsMenu />, {
      notifications: { notifications: mockNotifications },
    });

    const dispatchSpy = vi.spyOn(store, 'dispatch');

    // Simulate clicking the notifications menu button
    const button = screen.getByRole('button', { name: /notifications/i });
    fireEvent.click(button);

    // Simulating clicking on the clear button for notification #1
    const clearButton = screen.getByTestId('clear-button-1');
    fireEvent.click(clearButton);

    // Check if the correct action was dispatched
    expect(dispatchSpy).toHaveBeenCalledWith({
      type: 'notifications/clearNotification',
      payload: "1"
    });

    // Assert that the store state has been updated
    const state = store.getState();
    expect(state.notifications.notifications).toHaveLength(2);
    expect(state.notifications.notifications).not.toContainEqual(
      expect.objectContaining({ id: "1" })
    );
  });

  it('handles clear all clearable notifications', () => {
    const { store } = renderWithProvider(<NotificationsMenu />, {
      notifications: { notifications: mockNotifications },
    });

    const dispatchSpy = vi.spyOn(store, 'dispatch');

    // Simulate clicking the notifications menu button
    const button = screen.getByRole('button', { name: /notifications/i });
    fireEvent.click(button);

    // Simulating clicking on the clear button
    const clearAllButton = screen.getAllByRole('button', { name: /clear/i });
    fireEvent.click(clearAllButton[0]);

    // Check if the correct action was dispatched
    expect(dispatchSpy).toHaveBeenCalledWith({
      type: 'notifications/clearAllClearableNotifications',
    });

    // Assert that the store state has been updated
    const state = store.getState();
    expect(state.notifications.notifications).toHaveLength(1);
    expect(state.notifications.notifications).not.toContainEqual(
      expect.objectContaining({ id: "1" })
    );
    expect(state.notifications.notifications).not.toContainEqual(
      expect.objectContaining({ id: "2" })
    );
  });

  it('shows "No new notifications" when there are no notifications', () => {
    renderWithProvider(<NotificationsMenu />);  // No notifications

    // Simulate clicking the notifications menu button
    const button = screen.getByRole('button', { name: /notifications/i });
    fireEvent.click(button);

    // Check that the "No new notifications" message is displayed
    expect(screen.getByText('No new notifications')).toBeInTheDocument();
  });
});