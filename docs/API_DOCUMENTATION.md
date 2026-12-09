# API documentation and call paths

Machine-readable schemas are served at `/openapi.json` and interactive docs at `/docs`
when enabled. [API contracts](API_CONTRACTS.md) describes historical and shared payloads.
`backend/app/api/v1/analyses.py` and `shared/contracts` define actual runtime behavior.

| Entry point | Current behavior |
| --- | --- |
| `POST /api/v1/analyze/{text,url,image,video}` | Request-scoped analysis with a persisted report. Text and URL use JSON. Image and video use multipart. |
| `POST /api/v1/verify` | JSON `claim`, optional `title` and `skip_cache`. Returns structured evidence and cited Markdown. The result has no standalone investigation record. |
| `GET /api/v1/analyses`, `GET /api/v1/analyses/{id}` | Paginated analysis history and detail. |
| `DELETE /api/v1/analyses/{id}` | Deletes an analysis and associated derivative media through the orchestration path. |
| `GET /media/ela/{id}.png` | Path-confined derivative PNG. An authenticated workspace member selects their workspace using the `workspace` query parameter. An anonymous analysis uses its original session. |
| `GET /api/v1/health/live`, `/ready`, `/db` | Liveness, connectivity and registry status, and DB health. Readiness returns HTTP 503 when degraded. |

The posting routes for analysis and verification share a per-peer sliding window. A
limited request returns HTTP 429 with `Retry-After` and a request ID. Health and history
have separate controls. Pydantic produces validation responses through the canonical
error format. New evidence assessments leave the legacy confidence field null.

## Workspace intelligence

Sign in through `/api/v1/auth/login` and send the session cookie. The following
paths are relative to `/api/v1/workspaces/{workspace_id}/intelligence`.

| Method and path | Behavior |
| --- | --- |
| `GET /sources`, `POST /sources`, `PATCH /sources/{id}` | List sources, register an RSS or Atom URL with its permission note and poll interval, or change its enabled state. Source changes require owner or admin access. |
| `GET /events`, `GET /events/{id}`, `PATCH /events/{id}` | List events, inspect source reports and timestamped revisions, or record incident status. Status changes require analyst access or higher. |
| `GET /watches`, `POST /watches`, `PATCH /watches/{id}` | List rules, create a name and all-words match with low, normal or high priority, or change its enabled state. Watch changes require owner or admin access. |
| `GET /alerts`, `POST /alerts/{id}/acknowledge` | List alert priority, match terms, evidence and event IDs, or acknowledge a match once. Acknowledgment requires analyst access or higher. |

Source, event and alert lists accept `offset` and return up to 50 rows.
The event detail accepts independent `report_offset` and `revision_offset`
values. New watches apply to new and revised feed items.
