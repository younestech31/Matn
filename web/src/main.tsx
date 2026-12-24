import './styles/app.css';
import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { bridgeAdapter } from './api/bridge';
import { App } from './app/App';

// Keep a narrow global bridge handle for desktop smoke tests inspecting QWebChannel.
const globalHost = globalThis as unknown as { CE?: typeof bridgeAdapter };
if (!globalHost.CE) {
  globalHost.CE = bridgeAdapter;
}

const container = document.getElementById('matn-react-root');
if (container) {
  createRoot(container).render(
    <StrictMode>
      <App />
    </StrictMode>,
  );
}
