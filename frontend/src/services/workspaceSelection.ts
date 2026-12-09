const key = "sentilliq.activeWorkspace";
let selectedWorkspace: string | null = null;

try {
  selectedWorkspace = window.sessionStorage.getItem(key);
} catch {
  // The selection still works in memory when browser storage is disabled.
}

export function getSelectedWorkspace(): string | null {
  return selectedWorkspace;
}

export function selectWorkspace(workspaceId: string | null): void {
  selectedWorkspace = workspaceId;
  try {
    if (workspaceId) window.sessionStorage.setItem(key, workspaceId);
    else window.sessionStorage.removeItem(key);
  } catch {
    // The in-memory selection remains active.
  }
}
