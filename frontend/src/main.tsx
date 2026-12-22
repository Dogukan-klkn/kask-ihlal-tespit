import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter } from 'react-router';
import { initApi, tokenStore } from './api/client';
import { readConfig, type AppConfig } from './api/config';
import { App } from './App';
import { AuthProvider } from './auth/AuthContext';
import { clearAllFilters } from './lib/filterMemory';
import { ToastProvider } from './components/Toasts';
import { RealtimeProvider } from './socket/RealtimeProvider';
import './styles.css';

const root = createRoot(document.getElementById('root')!);
let config: AppConfig;
try {
  config = readConfig();
} catch (e) {
  root.render(<div className="center error-box">{(e as Error).message}</div>);
  throw e;
}

// An expired or revoked token sends the user back to the login page.
initApi(config, () => {
  tokenStore.clear();
  clearAllFilters();
  if (location.pathname !== '/login') location.assign('/login');
});

const queryClient = new QueryClient({ defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false } } });

root.render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <ToastProvider>
          <AuthProvider>
            <RealtimeProvider wsUrl={config.wsUrl}>
              <App />
            </RealtimeProvider>
          </AuthProvider>
        </ToastProvider>
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
);
