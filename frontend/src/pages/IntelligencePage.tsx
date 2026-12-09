import { useEffect, useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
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
import { loadAccount, type Workspace } from "../services/accountService";
import { httpClient } from "../services/http";
import { getSelectedWorkspace } from "../services/workspaceSelection";
import {
  formatTimestamp,
  normalizeApiError,
  type NormalizedApiError,
} from "../utils";

interface Feed {
  id: string;
  name: string;
  enabled: boolean;
  last_success_at: string | null;
  last_error: string | null;
}

interface Incident {
  id: string;
  title: string;
  state: "open" | "investigating" | "resolved" | "dismissed";
  updated_at: string;
}

interface Watch {
  id: string;
  name: string;
  keywords: string;
  priority: string;
  enabled: boolean;
}

interface Alert {
  id: string;
  rule_id: string;
  event_id: string;
  priority: string;
  matched_terms: string;
  last_matched_at: string;
  acknowledged_at: string | null;
}

interface Investigation {
  event: Incident;
  report_count: number;
  revision_count: number;
  reports: {
    id: string;
    url: string;
    title: string;
    summary: string;
    source_name: string;
    published_at: string | null;
    first_seen_at: string;
  }[];
  timeline: {
    id: string;
    action: string;
    title: string;
    summary: string;
    recorded_at: string;
  }[];
}

const input =
  "mt-1 block w-full rounded-md border border-border-subtle bg-canvas px-3 py-2 text-sm text-ink";
const eventStates = ["open", "investigating", "resolved", "dismissed"] as const;

function safeSourceLink(raw: string): string | undefined {
  try {
    const url = new URL(raw);
    if (
      ["http:", "https:"].includes(url.protocol) &&
      !url.username &&
      !url.password
    )
      return url.href;
  } catch {
    return undefined;
  }
}

export function IntelligencePage() {
  const [workspace, setWorkspace] = useState<Workspace | null | undefined>();
  const [snapshot, setSnapshot] = useState<{
    sources: Feed[];
    events: Incident[];
    watches: Watch[];
    alerts: Alert[];
  } | null>(null);
  const [detail, setDetail] = useState<Investigation | null>(null);
  const [error, setError] = useState<NormalizedApiError | null>(null);
  const [pending, setPending] = useState(false);
  const [revision, refresh] = useState(0);
  const [query, setQuery] = useSearchParams();
  const eventId = query.get("event");
  const base = workspace ? `/workspaces/${workspace.id}/intelligence` : null;
  const manager = workspace?.role === "owner" || workspace?.role === "admin";

  useEffect(() => {
    const controller = new AbortController();
    void loadAccount(controller.signal)
      .then((account) => {
        if (controller.signal.aborted) return;
        const selected = account.workspaces.find(
          (item) => item.id === getSelectedWorkspace(),
        );
        setWorkspace(selected ?? account.workspaces[0] ?? null);
      })
      .catch((cause: unknown) => {
        if (!controller.signal.aborted) setError(normalizeApiError(cause));
      });
    return () => controller.abort();
  }, []);

  useEffect(() => {
    if (!base) return;
    const controller = new AbortController();
    const options = { signal: controller.signal };
    void Promise.all([
      httpClient.get<Feed[]>(`${base}/sources`, options),
      httpClient.get<Incident[]>(`${base}/events`, options),
      httpClient.get<Watch[]>(`${base}/watches`, options),
      httpClient.get<Alert[]>(`${base}/alerts`, options),
    ])
      .then(([sources, events, watches, alerts]) => {
        if (!controller.signal.aborted)
          setSnapshot({
            sources: sources.data,
            events: events.data,
            watches: watches.data,
            alerts: alerts.data,
          });
      })
      .catch((cause: unknown) => {
        if (!controller.signal.aborted) setError(normalizeApiError(cause));
      });
    return () => controller.abort();
  }, [base, revision]);

  useEffect(() => {
    if (!base || !eventId) return;
    const controller = new AbortController();
    void httpClient
      .get<Investigation>(`${base}/events/${encodeURIComponent(eventId)}`, {
        signal: controller.signal,
      })
      .then(({ data }) => {
        if (!controller.signal.aborted) setDetail(data);
      })
      .catch((cause: unknown) => {
        if (!controller.signal.aborted) setError(normalizeApiError(cause));
      });
    return () => controller.abort();
  }, [base, eventId, revision]);

  function mutate(action: () => Promise<unknown>) {
    setPending(true);
    setError(null);
    void action()
      .then(() => refresh((count) => count + 1))
      .catch((cause: unknown) => setError(normalizeApiError(cause)))
      .finally(() => setPending(false));
  }

  function registerFeed(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!base) return;
    const form = event.currentTarget;
    const values = new FormData(form);
    mutate(async () => {
      await httpClient.post(`${base}/sources`, {
        name: String(values.get("name")),
        url: String(values.get("url")),
        permission_note: String(values.get("permission")),
        interval_seconds: Number(values.get("interval")) * 60,
      });
      form.reset();
    });
  }

  function createWatch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!base) return;
    const form = event.currentTarget;
    const values = new FormData(form);
    mutate(async () => {
      await httpClient.post(`${base}/watches`, {
        name: String(values.get("name")),
        keywords: String(values.get("keywords")),
        priority: String(values.get("priority")),
      });
      form.reset();
    });
  }

  const selected = detail?.event.id === eventId ? detail : null;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Event intelligence"
        description="Review reports collected from approved workspace feeds."
      />
      {error && <ErrorAlert error={error} />}
      {(workspace === undefined || (workspace && !snapshot)) && !error && (
        <LoadingState title="Loading workspace intelligence" />
      )}
      {workspace === null && (
        <Link className="font-medium text-accent underline" to="/account">
          Sign in to open a workspace
        </Link>
      )}
      {workspace && snapshot && (
        <div className="grid gap-4 xl:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle>Events in {workspace.name}</CardTitle>
              <Button
                variant="outline"
                onClick={() => {
                  setError(null);
                  refresh((count) => count + 1);
                }}
              >
                Refresh
              </Button>
            </CardHeader>
            <CardContent>
              {!snapshot.events.length && (
                <p>No events have been collected yet.</p>
              )}
              <ul className="space-y-3">
                {snapshot.events.map((record) => (
                  <li key={record.id}>
                    <button
                      type="button"
                      className="text-left font-medium text-accent underline"
                      onClick={() => {
                        setError(null);
                        setQuery({ event: record.id });
                      }}
                    >
                      {record.title}
                    </button>
                    <p className="text-xs text-ink-muted">
                      {record.state} · {formatTimestamp(record.updated_at)}
                    </p>
                  </li>
                ))}
              </ul>
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>Information sources</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              {!snapshot.sources.length && (
                <p>No feeds are configured for this workspace.</p>
              )}
              <ul className="space-y-3">
                {snapshot.sources.map((source) => (
                  <li key={source.id}>
                    <p className="font-medium">{source.name}</p>
                    <p className="text-sm text-ink-muted">
                      {source.enabled ? "Active" : "Paused"} ·{" "}
                      {source.last_success_at
                        ? formatTimestamp(source.last_success_at)
                        : "Awaiting first successful poll"}
                    </p>
                    {source.last_error && (
                      <p className="text-sm">{source.last_error}</p>
                    )}
                    {manager && (
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={pending}
                        onClick={() =>
                          mutate(() =>
                            httpClient.patch(`${base}/sources/${source.id}`, {
                              enabled: !source.enabled,
                            }),
                          )
                        }
                      >
                        {source.enabled ? "Pause feed" : "Resume feed"}
                      </Button>
                    )}
                  </li>
                ))}
              </ul>
              {manager && (
                <form onSubmit={registerFeed} className="max-w-md space-y-3">
                  <label className="block text-sm">
                    Feed name{" "}
                    <input
                      name="name"
                      className={input}
                      required
                      minLength={2}
                      maxLength={120}
                    />
                  </label>
                  <label className="block text-sm">
                    RSS or Atom URL{" "}
                    <input name="url" type="url" className={input} required />
                  </label>
                  <label className="block text-sm">
                    Permission and terms{" "}
                    <textarea
                      name="permission"
                      className={input}
                      required
                      minLength={10}
                      maxLength={500}
                    />
                  </label>
                  <label className="block text-sm">
                    Poll interval in minutes{" "}
                    <input
                      name="interval"
                      type="number"
                      className={input}
                      required
                      min={5}
                      max={1440}
                      defaultValue={15}
                    />
                  </label>
                  <Button type="submit" disabled={pending}>
                    Register feed
                  </Button>
                </form>
              )}
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>Watch rules</CardTitle>
            </CardHeader>
            <CardContent className="space-y-3">
              {snapshot.watches.length === 0 && (
                <p>No watch rules configured.</p>
              )}
              {snapshot.watches.map((watch) => (
                <div
                  className="flex flex-wrap items-center justify-between gap-3"
                  key={watch.id}
                >
                  <div>
                    <p className="font-medium">{watch.name}</p>
                    <p className="text-sm text-ink-muted">
                      {watch.keywords} · {watch.priority} priority
                      {!watch.enabled && " · paused"}
                    </p>
                  </div>
                  {manager && (
                    <Button
                      variant="outline"
                      disabled={pending}
                      onClick={() =>
                        mutate(() =>
                          httpClient.patch(`${base}/watches/${watch.id}`, {
                            enabled: !watch.enabled,
                          }),
                        )
                      }
                    >
                      {watch.enabled ? "Pause watch" : "Resume watch"}
                    </Button>
                  )}
                </div>
              ))}
              {manager && (
                <form
                  className="space-y-3 border-t border-border-subtle pt-3"
                  onSubmit={createWatch}
                >
                  <label className="block text-sm">
                    Watch name
                    <input
                      name="name"
                      className={input}
                      required
                      minLength={2}
                      maxLength={120}
                    />
                  </label>
                  <label className="block text-sm">
                    Match all words in new or updated reports
                    <input
                      name="keywords"
                      className={input}
                      required
                      minLength={2}
                      maxLength={200}
                    />
                  </label>
                  <label className="block text-sm">
                    Priority
                    <select
                      name="priority"
                      className={input}
                      defaultValue="normal"
                    >
                      <option value="low">Low</option>
                      <option value="normal">Normal</option>
                      <option value="high">High</option>
                    </select>
                  </label>
                  <Button type="submit" disabled={pending}>
                    Create watch
                  </Button>
                </form>
              )}
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>Alerts</CardTitle>
            </CardHeader>
            <CardContent className="space-y-3">
              {snapshot.alerts.length === 0 && <p>No matching reports yet.</p>}
              {snapshot.alerts.map((alert) => (
                <div
                  className="flex flex-wrap items-center justify-between gap-3"
                  key={alert.id}
                >
                  <div>
                    <Link
                      className="font-medium text-accent underline"
                      to={`?event=${alert.event_id}`}
                    >
                      {snapshot.watches.find(
                        (watch) => watch.id === alert.rule_id,
                      )?.name ?? "Open matched event"}
                    </Link>
                    <p className="text-sm text-ink-muted">
                      {alert.priority} priority · {alert.matched_terms} ·{" "}
                      {formatTimestamp(alert.last_matched_at)}
                    </p>
                  </div>
                  {alert.acknowledged_at ? (
                    <p className="text-sm">Acknowledged</p>
                  ) : (
                    workspace.role !== "viewer" && (
                      <Button
                        variant="outline"
                        disabled={pending}
                        onClick={() =>
                          mutate(() =>
                            httpClient.post(
                              `${base}/alerts/${alert.id}/acknowledge`,
                            ),
                          )
                        }
                      >
                        Acknowledge
                      </Button>
                    )
                  )}
                </div>
              ))}
            </CardContent>
          </Card>
          {eventId && !selected && !error && (
            <LoadingState title="Loading event evidence" />
          )}
          {selected && (
            <Card className="xl:col-span-2">
              <CardHeader>
                <CardTitle>{selected.event.title}</CardTitle>
              </CardHeader>
              <CardContent className="space-y-5">
                {workspace.role === "viewer" ? (
                  <p>Status {selected.event.state}</p>
                ) : (
                  <label className="block max-w-xs text-sm">
                    Investigation status
                    <select
                      className={input}
                      value={selected.event.state}
                      disabled={pending}
                      onChange={(event) => {
                        const state = event.target.value;
                        mutate(() =>
                          httpClient.patch(
                            `${base}/events/${selected.event.id}`,
                            { state },
                          ),
                        );
                      }}
                    >
                      {eventStates.map((state) => (
                        <option key={state} value={state}>
                          {state}
                        </option>
                      ))}
                    </select>
                  </label>
                )}
                <section className="space-y-3">
                  <h3 className="font-semibold">
                    Source reports ({selected.report_count})
                  </h3>
                  {selected.reports.map((report) => (
                    <article key={report.id}>
                      <a
                        className="font-medium text-accent underline"
                        href={safeSourceLink(report.url)}
                        target="_blank"
                        rel="noreferrer"
                      >
                        {report.title}
                      </a>
                      <p className="text-sm text-ink-muted">
                        {report.source_name} ·{" "}
                        {formatTimestamp(
                          report.published_at ?? report.first_seen_at,
                        )}
                      </p>
                      {report.summary && (
                        <p className="text-sm">{report.summary}</p>
                      )}
                    </article>
                  ))}
                </section>
                <section className="space-y-3">
                  <h3 className="font-semibold">
                    Evidence timeline ({selected.revision_count})
                  </h3>
                  {selected.timeline.map((entry) => (
                    <article key={entry.id}>
                      <p className="text-sm font-medium">{entry.title}</p>
                      <p className="text-xs text-ink-muted">
                        {entry.action} · {formatTimestamp(entry.recorded_at)}
                      </p>
                      {entry.summary && (
                        <p className="text-sm">{entry.summary}</p>
                      )}
                    </article>
                  ))}
                </section>
              </CardContent>
            </Card>
          )}
        </div>
      )}
    </div>
  );
}
