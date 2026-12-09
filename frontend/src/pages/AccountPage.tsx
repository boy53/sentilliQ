import { useEffect, useState, type FormEvent } from "react";
import { PageHeader } from "../components/common/PageHeader";
import {
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  ErrorAlert,
  LoadingState,
} from "../components/ui";
import { useAnalysisSession } from "../hooks/analysisSessionContext";
import {
  addWorkspace,
  grantMembership,
  loadAccount,
  loadMembers,
  revokeMembership,
  signIn,
  signOut,
  type AccountSession,
  type GrantedRole,
  type WorkspaceMember,
} from "../services/accountService";
import {
  getSelectedWorkspace,
  selectWorkspace,
} from "../services/workspaceSelection";
import { normalizeApiError, type NormalizedApiError } from "../utils/errors";

const fieldClass =
  "block w-full rounded-md border border-border-subtle bg-canvas px-3 py-2 text-sm text-ink";

export function AccountPage() {
  const { clearAnalysisSession } = useAnalysisSession();
  const [account, setAccount] = useState<AccountSession | null>(null);
  const [error, setError] = useState<NormalizedApiError | null>(null);
  const [pending, setPending] = useState(false);
  const [register, setRegister] = useState(false);
  const [selection, setSelection] = useState(getSelectedWorkspace);
  const [members, setMembers] = useState<WorkspaceMember[]>([]);
  const [reload, setReload] = useState(0);
  const chosen =
    account?.workspaces.find((workspace) => workspace.id === selection) ??
    account?.workspaces[0];
  const canManage = chosen?.role === "owner" || chosen?.role === "admin";

  useEffect(() => {
    const controller = new AbortController();
    void loadAccount(controller.signal)
      .then((state) => {
        if (controller.signal.aborted) return;
        setAccount(state);
        const available = state.workspaces.find(
          (workspace) => workspace.id === getSelectedWorkspace(),
        );
        selectWorkspace(available?.id ?? state.workspaces[0]?.id ?? null);
        setSelection(getSelectedWorkspace());
      })
      .catch((cause: unknown) => {
        if (!controller.signal.aborted) setError(normalizeApiError(cause));
      });
    return () => controller.abort();
  }, []);

  useEffect(() => {
    if (!chosen || !canManage) return;
    const controller = new AbortController();
    void loadMembers(chosen.id, controller.signal)
      .then((results) => {
        if (!controller.signal.aborted) setMembers(results);
      })
      .catch((cause: unknown) => {
        if (!controller.signal.aborted) setError(normalizeApiError(cause));
      });
    return () => controller.abort();
  }, [chosen, canManage, reload]);

  function setActive(id: string | null) {
    selectWorkspace(id);
    setSelection(id);
    setMembers([]);
    clearAnalysisSession?.();
  }

  async function request(action: () => Promise<void>) {
    setError(null);
    setPending(true);
    try {
      await action();
    } catch (cause) {
      setError(normalizeApiError(cause));
    } finally {
      setPending(false);
    }
  }

  function handleCredentials(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const values = new FormData(form);
    void request(async () => {
      const state = await signIn(
        String(values.get("email")),
        String(values.get("password")),
        register ? String(values.get("workspace")) : undefined,
      );
      form.reset();
      setActive(state.workspaces[0]?.id ?? null);
      setAccount(state);
    });
  }

  function handleWorkspace(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const name = String(new FormData(form).get("name"));
    void request(async () => {
      const workspace = await addWorkspace(name);
      setAccount(
        (state) =>
          state && { ...state, workspaces: [...state.workspaces, workspace] },
      );
      setActive(workspace.id);
      form.reset();
    });
  }

  function handleMembership(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!chosen) return;
    const form = event.currentTarget;
    const values = new FormData(form);
    void request(async () => {
      await grantMembership(
        chosen.id,
        String(values.get("account")),
        values.get("role") as GrantedRole,
      );
      form.reset();
      setReload((count) => count + 1);
    });
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Account and workspace"
        description="Manage your session and workspace access."
      />
      {error && <ErrorAlert error={error} />}
      {!account && !error && <LoadingState title="Checking your session" />}
      {account && !account.account_id && (
        <Card>
          <CardHeader>
            <CardTitle>{register ? "Create account" : "Sign in"}</CardTitle>
          </CardHeader>
          <CardContent>
            <form className="max-w-sm space-y-4" onSubmit={handleCredentials}>
              <label className="block text-sm">
                Email
                <input
                  className={fieldClass}
                  name="email"
                  type="email"
                  maxLength={254}
                  autoComplete="username"
                  required
                />
              </label>
              <label className="block text-sm">
                Password
                <input
                  className={fieldClass}
                  name="password"
                  type="password"
                  minLength={12}
                  maxLength={256}
                  autoComplete={register ? "new-password" : "current-password"}
                  required
                />
              </label>
              {register && (
                <label className="block text-sm">
                  Workspace name
                  <input
                    className={fieldClass}
                    name="workspace"
                    minLength={2}
                    maxLength={120}
                    required
                  />
                </label>
              )}
              <div className="flex flex-wrap gap-2">
                <Button type="submit" isLoading={pending}>
                  {register ? "Create account" : "Sign in"}
                </Button>
                {account.registration_enabled && (
                  <Button
                    variant="outline"
                    disabled={pending}
                    onClick={() => setRegister(!register)}
                  >
                    {register ? "Use an existing account" : "Register"}
                  </Button>
                )}
              </div>
            </form>
          </CardContent>
        </Card>
      )}
      {account?.account_id && (
        <>
          <Card>
            <CardHeader>
              <CardTitle>Workspace selection</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <p className="text-sm">{account.email}</p>
              <label className="block text-sm">
                Account ID
                <input
                  className={fieldClass}
                  value={account.account_id}
                  readOnly
                />
              </label>
              {chosen && (
                <label className="block text-sm">
                  Active workspace
                  <select
                    className={fieldClass}
                    value={chosen.id}
                    disabled={pending}
                    onChange={(event) => setActive(event.target.value)}
                  >
                    {account.workspaces.map((workspace) => (
                      <option key={workspace.id} value={workspace.id}>
                        {workspace.name} ({workspace.role})
                      </option>
                    ))}
                  </select>
                </label>
              )}
              <form className="max-w-sm space-y-2" onSubmit={handleWorkspace}>
                <label className="block text-sm">
                  New workspace name
                  <input
                    className={fieldClass}
                    name="name"
                    minLength={2}
                    maxLength={120}
                    required
                  />
                </label>
                <Button type="submit" disabled={pending}>
                  Create workspace
                </Button>
              </form>
              <Button
                variant="outline"
                disabled={pending}
                onClick={() =>
                  void request(async () => {
                    await signOut();
                    setActive(null);
                    setAccount({
                      ...account,
                      account_id: null,
                      email: null,
                      workspaces: [],
                    });
                  })
                }
              >
                Sign out
              </Button>
            </CardContent>
          </Card>
          {chosen && canManage && (
            <Card>
              <CardHeader>
                <CardTitle>Workspace members</CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                <ul className="space-y-2">
                  {members.map((member) => (
                    <li
                      key={member.account_id}
                      className="flex items-center justify-between gap-3 text-sm"
                    >
                      <span>
                        {member.email} · {member.role}
                      </span>
                      {member.role !== "owner" &&
                        (chosen.role === "owner" ||
                          member.role !== "admin") && (
                          <Button
                            variant="outline"
                            size="sm"
                            disabled={pending}
                            onClick={() =>
                              void request(async () => {
                                await revokeMembership(
                                  chosen.id,
                                  member.account_id,
                                );
                                setReload((count) => count + 1);
                              })
                            }
                          >
                            Remove access
                          </Button>
                        )}
                    </li>
                  ))}
                </ul>
                <form
                  className="max-w-sm space-y-2"
                  onSubmit={handleMembership}
                >
                  <label className="block text-sm">
                    Member account ID
                    <input className={fieldClass} name="account" required />
                  </label>
                  <label className="block text-sm">
                    Member role
                    <select
                      className={fieldClass}
                      name="role"
                      defaultValue="analyst"
                    >
                      <option value="analyst">Analyst</option>
                      <option value="viewer">Viewer</option>
                      {chosen.role === "owner" && (
                        <option value="admin">Admin</option>
                      )}
                    </select>
                  </label>
                  <Button type="submit" disabled={pending}>
                    Save access
                  </Button>
                </form>
              </CardContent>
            </Card>
          )}
        </>
      )}
    </div>
  );
}
