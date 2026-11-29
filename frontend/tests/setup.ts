import "@testing-library/jest-dom/vitest";
import { afterEach, beforeEach } from "vitest";

function installMatchMediaMock() {
  Object.defineProperty(window, "matchMedia", {
    writable: true,
    configurable: true,
    value: (query: string) => ({
      matches: query === "(prefers-color-scheme: dark)",
      media: query,
      onchange: null,
      addListener: () => undefined,
      removeListener: () => undefined,
      addEventListener: () => undefined,
      removeEventListener: () => undefined,
      dispatchEvent: () => false,
    }),
  });
}

if (typeof URL.createObjectURL !== "function") {
  Object.defineProperty(URL, "createObjectURL", {
    writable: true,
    configurable: true,
    value: () => "blob:test-preview",
  });
}

if (typeof URL.revokeObjectURL !== "function") {
  Object.defineProperty(URL, "revokeObjectURL", {
    writable: true,
    configurable: true,
    value: () => undefined,
  });
}

if (
  typeof SVGElement !== "undefined" &&
  typeof (SVGElement.prototype as unknown as { createSVGRect?: unknown })
    .createSVGRect !== "function"
) {
  Object.defineProperty(SVGElement.prototype, "createSVGRect", {
    writable: true,
    configurable: true,
    value: () => ({ x: 0, y: 0, width: 0, height: 0 }),
  });
}

installMatchMediaMock();

beforeEach(() => {
  installMatchMediaMock();
});

afterEach(() => {
  window.localStorage.clear();
  document.documentElement.classList.remove("dark");
  document.documentElement.style.colorScheme = "";
});
