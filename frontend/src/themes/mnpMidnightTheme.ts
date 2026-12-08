import { defineTheme } from '@astryxdesign/core/theme';
import { neutralTheme } from '@astryxdesign/theme-neutral';

export const colorModes = ['dark'] as const;

export const mnpMidnightTheme = defineTheme({
  name: 'mnp-midnight',
  extends: neutralTheme,
  typography: {
    scale: { base: 15, ratio: 1.2 },
    body: {
      family: 'Mona Sans',
      fallbacks: 'ui-sans-serif, system-ui, sans-serif',
      weight: '400',
    },
    heading: {
      family: 'Mona Sans',
      fallbacks: 'ui-sans-serif, system-ui, sans-serif',
      weight: '300',
    },
  },
  radius: {
    base: 0,
    multiplier: 0,
  },
  tokens: {
    '--font-family-body': '"Mona Sans", ui-sans-serif, system-ui, sans-serif',
    '--font-family-heading': '"Mona Sans", ui-sans-serif, system-ui, sans-serif',
    '--color-background-body': 'oklch(14% 0.048 264)',
    '--color-background-surface': 'oklch(18.5% 0.052 264)',
    '--color-background-card': 'oklch(18.5% 0.052 264)',
    '--color-background-popover': 'oklch(23% 0.055 264)',
    '--color-background-muted': 'oklch(18.5% 0.052 264)',
    '--color-text-primary': 'oklch(95% 0.016 250)',
    '--color-text-secondary': 'oklch(73% 0.04 256)',
    '--color-text-accent': 'oklch(80% 0.11 230)',
    '--color-accent': 'oklch(80% 0.11 230)',
    '--color-accent-muted': 'oklch(29% 0.058 264)',
    '--color-on-accent': 'oklch(16% 0.05 264)',
    '--color-icon-accent': 'oklch(80% 0.11 230)',
    '--color-icon-primary': 'oklch(95% 0.016 250)',
    '--color-icon-secondary': 'oklch(73% 0.04 256)',
    '--color-border': 'oklch(29% 0.058 264)',
    '--color-border-emphasized': 'oklch(40% 0.06 262)',
    '--color-border-control': 'oklch(40% 0.06 262)',
    '--color-error': 'oklch(72% 0.15 27)',
    '--color-success': 'oklch(76% 0.13 150)',
    '--color-skeleton': 'oklch(23% 0.055 264)',
    '--radius-none': '0px',
    '--radius-inner': '0px',
    '--radius-element': '0px',
    '--radius-container': '0px',
    '--radius-page': '0px',
  },
});
