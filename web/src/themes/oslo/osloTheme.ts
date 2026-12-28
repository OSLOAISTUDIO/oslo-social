import { defineTheme } from '@astryxdesign/core/theme';
import { neutralTheme } from '@astryxdesign/theme-neutral';

export const colorModes = ['light'];
const one = (v: string): [string, string] => [v, v];

export const osloTheme = defineTheme({
  name: 'oslo',
  extends: neutralTheme,
  typography: {
    scale: { base: 15, ratio: 1.2 },
    body: { family: 'Inter Variable', fallbacks: 'Inter, system-ui, sans-serif' },
    heading: { family: 'Inter Variable', fallbacks: 'Inter, system-ui, sans-serif', weight: '400' },
  },
  radius: { base: 0, multiplier: 0 },
  tokens: {
    '--color-background-body': one('#FFFFFF'),
    '--color-background-surface': one('#FFFFFF'),
    '--color-background-card': one('#FFFFFF'),
    '--color-background-muted': one('#F7F7F5'),
    '--color-text-primary': one('#0A0A0A'),
    '--color-text-secondary': one('rgba(10,10,10,.72)'),
    '--color-text-accent': one('#275279'),
    '--color-accent': one('#275279'),
    '--color-on-accent': one('#FFFFFF'),
    '--color-border': one('rgba(10,10,10,.12)'),
    '--color-border-control': one('rgba(10,10,10,.5)'),
    '--color-border-emphasized': one('rgba(10,10,10,.5)'),
    '--color-info': one('#275279'),
    '--color-info-muted': one('#EEF2F5'),
    '--color-text-info': one('#275279'),
    '--color-on-info-muted': one('#0A0A0A'),
    '--shadow-low': 'none',
    '--shadow-med': '0 8px 24px rgba(10,10,10,.08)',
  },
});
