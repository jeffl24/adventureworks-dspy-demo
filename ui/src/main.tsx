import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import { configureAuth } from './lib/auth.ts'
import App from './components/App/App.tsx'
import { Provider } from 'react-redux';
import { store } from './store.tsx';
import { EmitterProvider } from './context/emitterContext.tsx';

configureAuth();

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <Provider store={store}>
      <EmitterProvider>
        <BrowserRouter>
          <App />
        </BrowserRouter>
      </EmitterProvider>
    </Provider>
  </StrictMode>,
)
