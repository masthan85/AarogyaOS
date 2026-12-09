import { type Theme, themes } from '../tokens';

/** WCAG 2.x relative luminance and contrast ratio. */
function luminance(hex: string): number {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}
function contrast(a: string, b: string): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

type Pair = [keyof Theme, keyof Theme];

// Every text colour against every background it is drawn on in the components.
const TEXT: Pair[] = [
  ['text', 'background'], ['text', 'surface'], ['textMuted', 'background'], ['textMuted', 'surface'], ['textMuted', 'neutralSoft'],
  ['primary', 'surface'], ['primary', 'background'], ['primary', 'primarySoft'], ['primaryText', 'primary'],
  ['danger', 'surface'], ['danger', 'dangerSoft'], ['dangerText', 'danger'],
  ['warning', 'surface'], ['warning', 'background'], ['warning', 'warningSoft'],
  ['success', 'surface'], ['success', 'successSoft'], ['ai', 'surface'], ['ai', 'aiSoft'],
  ['heroText', 'hero'], ['heroMuted', 'hero'],
];
// The outline of a control a person types into (WCAG 1.4.11, non-text contrast).
const CONTROLS: Pair[] = [['inputBorder', 'surface'], ['inputBorder', 'background']];

describe.each(Object.entries(themes))('%s theme', (_name, theme) => {
  it.each(TEXT)('%s on %s meets AA for text (4.5:1)', (fg, bg) => {
    expect(contrast(theme[fg], theme[bg])).toBeGreaterThanOrEqual(4.5);
  });
  it.each(CONTROLS)('%s on %s meets 3:1 for a control boundary', (fg, bg) => {
    expect(contrast(theme[fg], theme[bg])).toBeGreaterThanOrEqual(3);
  });
});
