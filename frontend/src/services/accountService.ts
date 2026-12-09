import { httpClient } from "./http";

export type WorkspaceRole = "owner" | "admin" | "analyst" | "viewer";
export type GrantedRole = Exclude<WorkspaceRole, "owner">;

export interface Workspace {
  id: string;
  name: string;
  role: WorkspaceRole;
}

export interface WorkspaceMember {
  account_id: string;
  email: string;
  role: WorkspaceRole;
}

export interface AccountSession {
  account_id: string | null;
  email: string | null;
  workspaces: Workspace[];
  require_auth: boolean;
  registration_enabled: boolean;
}

export async function loadAccount(
  signal?: AbortSignal,
): Promise<AccountSession> {
  return (await httpClient.get<AccountSession>("/auth/session", { signal }))
    .data;
}

export async function signIn(
  email: string,
  password: string,
  workspace?: string,
): Promise<AccountSession> {
  const registration =
    workspace === undefined ? {} : { workspace: { name: workspace } };
  return (
    await httpClient.post<AccountSession>(
      workspace === undefined ? "/auth/login" : "/auth/register",
      { email, password, ...registration },
    )
  ).data;
}

export async function signOut(): Promise<void> {
  await httpClient.post("/auth/logout");
}

export async function addWorkspace(name: string): Promise<Workspace> {
  return (await httpClient.post<Workspace>("/workspaces", { name })).data;
}

export async function loadMembers(
  workspaceId: string,
  signal?: AbortSignal,
): Promise<WorkspaceMember[]> {
  return (
    await httpClient.get<WorkspaceMember[]>(
      `/workspaces/${workspaceId}/members`,
      {
        signal,
      },
    )
  ).data;
}

export async function grantMembership(
  workspaceId: string,
  accountId: string,
  role: GrantedRole,
): Promise<WorkspaceMember> {
  return (
    await httpClient.put<WorkspaceMember>(
      `/workspaces/${workspaceId}/members`,
      {
        account_id: accountId,
        role,
      },
    )
  ).data;
}

export async function revokeMembership(
  workspaceId: string,
  accountId: string,
): Promise<void> {
  await httpClient.delete(`/workspaces/${workspaceId}/members/${accountId}`);
}
