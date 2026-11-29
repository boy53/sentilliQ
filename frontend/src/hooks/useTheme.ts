import { useContext } from "react";
import {
  ThemeContext,
  type ThemeContextValue,
  resolveSystemTheme,
} from "./themeContext";

export function useTheme(): ThemeContextValue {
  const ctx = useContext(ThemeContext);
  if (ctx) {
    return ctx;
  }

  // Safe fallback when components are rendered standalone in unit tests.
  return {
    theme: "dark",
    resolvedTheme: resolveSystemTheme(),
    setTheme: () => undefined,
    toggleTheme: () => undefined,
  };
}
