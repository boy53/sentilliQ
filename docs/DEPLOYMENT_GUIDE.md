# Deployment and staging verification

For local development, follow the repository [README](../README.md) and
[database setup guide](DATABASE_SETUP.md). Run Alembic from `backend/` using the
environment-specific connection, then start the API and frontend. Use a freshly
migrated scratch database for smoke testing.

For an authorized private staging environment, create a separate PostgreSQL database and
secret scope. Configure a TLS ingress, a permitted frontend origin, a model manifest
with cleared commercial usage, staged artifacts, durable media and a restricted egress
policy. Build the frontend with the staged `VITE_API_BASE_URL`. Run
`python scripts/fetch_models.py --strict` with the staging credentials and run
`alembic upgrade head` from `backend/` against staging after a restorable backup.
This repository's blueprint currently embeds model fetch and migration in the start
command. Separate them before rolling out multiple replicas.

Check health and OpenAPI, issue one authorized real-source investigation, persist and
retrieve a temporary analysis, confirm tenant isolation across two accounts, exercise
an outage, and verify boot with restored data. Record the artifact/version digests and
deployment timings. Verify a previous app build works with the migrated schema before
calling a rollback rehearsed. No cloud deployment or public exposure was performed.
