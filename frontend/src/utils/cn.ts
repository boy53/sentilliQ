export type ClassValue =
  | string
  | number
  | boolean
  | null
  | undefined
  | Record<string, boolean | null | undefined>;

export function cn(...inputs: ClassValue[]): string {
  const classes: string[] = [];

  for (const input of inputs) {
    if (!input || typeof input === "boolean") {
      continue;
    }
    if (typeof input === "string" || typeof input === "number") {
      const trimmed = String(input).trim();
      if (trimmed) {
        classes.push(trimmed);
      }
      continue;
    }
    for (const [key, enabled] of Object.entries(input)) {
      if (enabled) {
        classes.push(key);
      }
    }
  }

  return classes.join(" ");
}
