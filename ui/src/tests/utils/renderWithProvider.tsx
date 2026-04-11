import { render } from '@testing-library/react';
import { RootState } from '../../store';
import { Provider } from 'react-redux';
import { createTestStore } from './../utils/createTestStore';

export const renderWithProvider = (
  children: React.ReactNode,
  initialState?: Partial<RootState>,
  options = {}
) => {
  const store = createTestStore(initialState);
  const renderedComponent = render(<Provider store={store}>{children}</Provider>, options);

  return {
    ...renderedComponent,
    store,
  }
};