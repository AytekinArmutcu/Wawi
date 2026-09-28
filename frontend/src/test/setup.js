// Gemeinsame Vorbereitung fuer alle Vitest-Tests (vite.config.mjs, `test`).
//
// * Die DOM-Matcher von jest-dom (`toBeInTheDocument`, `toHaveTextContent` …).
//   Version 7 hat keinen eigenen Vitest-Einstieg mehr, deshalb `expect.extend`.
// * Nach jedem Test wird gerendertes DOM entfernt und `localStorage` geleert -
//   die Anwendung legt dort Token und Nutzer ab, und ein Test soll nie vom
//   vorherigen erben.
import { afterEach, expect } from 'vitest';
import { cleanup } from '@testing-library/react';
import * as matchers from '@testing-library/jest-dom/matchers';

expect.extend(matchers);

afterEach(() => {
  cleanup();
  window.localStorage.clear();
});
