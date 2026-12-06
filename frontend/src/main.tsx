import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { Theme } from '@astryxdesign/core/theme';
import { App } from './App';
import { mnpMidnightTheme } from './themes/mnpMidnightTheme';
import './styles/mnp.css';

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <Theme theme={mnpMidnightTheme} mode="dark">
      <App />
    </Theme>
  </StrictMode>,
);
