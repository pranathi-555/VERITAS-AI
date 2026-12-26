import '@testing-library/jest-dom/vitest';
import { vi } from 'vitest';

// jsdom doesn't implement scrollTo or scrollIntoView by default.
window.scrollTo = vi.fn();
Element.prototype.scrollIntoView = vi.fn();

// Provide plain matchMedia stub so vi.restoreAllMocks() never clears it.
Object.defineProperty(window, 'matchMedia', {
  writable: true,
  value: (query: string) => ({
    matches: false,
    media: query,
    onchange: null,
    addListener: () => {},
    removeListener: () => {},
    addEventListener: () => {},
    removeEventListener: () => {},
    dispatchEvent: () => false,
  }),
});
