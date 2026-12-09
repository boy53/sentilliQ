# Implementation progress

## Approved engineering execution, 7 December 2026

Working directory `G:/My Drive/final fyp`. The recoverable baseline is in
`%LOCALAPPDATA%/multimodal-misinfo-fyp/engineering-baselines/20261207T064620Z`.
It records HEAD, the tracked binary diff, the complete status and a ZIP of 159 existing
edited and untracked files. Ignored credentials, databases and model weights stayed in
place. The baseline includes the preceding PostgreSQL duration fix, rate limiting work,
frontend dependency changes, evaluation artifacts and existing user changes.

P0 additions after that snapshot implement account sessions, workspace roles, access scopes
for analysis history, media, cache, and deletion, a connection-time public URL policy, bounded
untrusted response parsing, HTTP 503 readiness and persistent local geocoding cache. Evidence
assessment now uses citation gates and keeps a nullable legacy confidence field for old
reports. Research-only and unapproved text classifiers are gated in hosted environments.
See [issue tracker](ISSUE_TRACKER.md) and [requirements traceability](REQUIREMENTS_TRACEABILITY.md).

### Database and compatibility

Revision `20261207_0004` adds accounts, workspaces, memberships, login sessions, access audit
records and an indexed analysis scope. Rows from older revisions retain their data and have
no automatic owner. HTTP sessions cannot claim those rows. A future owner-attribution
migration requires a reviewed mapping. Downgrade refuses to strip ownership once access
data exists. First-party HTTP cookies are required for the web account experience.

### Evidence and model release gates

- Paired TinyBERT evaluation used 3,413 fixed test rows. At temperatures 0.95 and
  1.18 respectively, v2 and v2-2 achieved 87.87% and 87.58% accuracy, 3.05% and
  3.82% expected calibration error, and 0.233 and 0.247 negative log likelihood.
  The v2-2 model card now uses its saved validation temperature of 1.18.
  The hosted classifier gate remains closed because commercial rights are unresolved.
- In the archived 60-case evidence replay, the old assessment made 31 decisive calls.
  Fourteen were correct, and 12 of the 20 insufficient-evidence cases received a decisive call.
  The new assessment abstained on all 60. Decisive accuracy is undefined at zero coverage.
- In a new live run on the same 60 historical claims, the system abstained on all 60,
  cited URLs on nine cases and recovered zero reference URLs. This sample measures a
  known retrieval gap. Independent held-out evidence coverage, relevance and precision
  remain release requirements for automatic decisive assessments.

### Persistent ingestion and in-app monitoring

Revisions `20261207_0005` and `20261207_0006` add a workspace feed registry,
poll leases and run records, source reports, events, report revisions, watch rules,
and alerts. Owner and admin roles manage approved feeds and watches. Analyst and
higher roles may update incident status and acknowledge alerts. Each rule can produce
one alert per event. A match requires all watch words in the title or summary of a
new or revised report. Acknowledgments are durable and record the acting account.

The API is in `backend/app/api/v1/intelligence.py`, the worker runs
`python -m app.workers.ingest_feeds`, and the React route is `/intelligence`.
The focused feed and migration regression command passed all four tests. It checks
report deduplication, revision history, a single alert after a repeat match, idempotent
acknowledgment, tenant scope and migration schema parity. A live USGS Atom fetch
returned 42 items in 1.26 s through the bounded connection-pinned HTTP client.
The feed uses the documented USGS earthquake feed and credits the agency.
[Feed documentation](https://earthquake.usgs.gov/earthquakes/feed/v1.0/atom.php)
[USGS copyrights and credits](https://www.usgs.gov/information-policies-and-instructions/copyrights-and-credits)

On 8 December 2026, PostgreSQL 16.16 passed the empty schema upgrade, downgrade to
`20261130_0002`, and re-upgrade to `20261207_0006`. The first live test exposed
one automatic merge between distinct items from the same feed. After changing
that association rule, the rerun persisted 42 reports, 42 events and 42 alerts in
2.32 s. The populated schema refused the watch downgrade. A custom-format dump
restored into a separate database at revision `20261207_0006` with all 42 reports,
events and alerts. This was an isolated run with one source and one watch.

Frontend lint, type checking and production build passed, and Vitest reported
49 of 49 passing. An initial full Python suite had 211 passes and eight failures.
One failure exposed loss of the anonymous scope cookie when a failed analysis
was persisted and returned via the error handler. The other failures exercised
old schema, hosted access and evidence-decision assumptions. A focused rerun
passed all nine selected regressions, including the cookie recovery and
the shared media timeout check. A complete Python rerun after the repairs is
still pending.

### Remaining release work

Use the issue tracker for outstanding regression and release evidence. Event
correlation uses bounded lexical and date checks, and its quality still requires
measurement. The pending capabilities include analyst merge and split, durable
on-demand inference, cross-modal event linking, additional approved source adapters,
alert delivery beyond the application, and deployed capacity and reliability tests.
No hosted deployment was performed.
