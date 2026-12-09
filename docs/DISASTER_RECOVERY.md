# Disaster recovery

Back up PostgreSQL and the associated media objects with a matching release and model
manifest. Record revision, backup timestamp, row and object counts, storage retention
and operator ownership. Store secrets through the provider's secret store.

For a rehearsal, use a separate empty target database, independent credentials and a fresh
media root. Generate a PostgreSQL custom-format dump with `pg_dump --format=custom`,
restore with `pg_restore --exit-on-error` to that empty target, and copy the corresponding
media snapshot. Compare Alembic revision, row and object counts and asset checksums.
Restart staging pointed at the restored copies and exercise a history read, a cited result,
ELA retrieval and a new authorized write. Record elapsed time, missing writes
and any differences. Perform restores with the command versions in
[database setup](DATABASE_SETUP.md).

The isolated PostgreSQL 16 drill restored two upload metadata records and the expected
schema revision in about 2.1 seconds for the database dump, restore and validation.
It used a scratch database and had no stored media bundle. Production recovery time
and recovery point remain unmeasured. When reversing
the video duration migration, rows above 60 seconds must be handled before the old
constraint can be restored. Prefer compatible application rollback and planned forward
schema recovery while preserving data.
