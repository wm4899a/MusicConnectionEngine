# Database Setup and Recovery

## Requirements

The reference environment uses PostgreSQL 18.3.

The application reads database connection settings from
environment variables.

| Variable | Default |
|---|---|
| DB_NAME | music_connection_engine |
| DB_HOST | localhost |
| DB_PORT | 5432 |
| DB_USER | PostgreSQL client default |
| DB_PASSWORD | No explicit default |

Configure credentials according to the local PostgreSQL
installation. Do not commit passwords or environment files.

For PostgreSQL command-line tools, configure equivalent
PGHOST, PGPORT, PGUSER and authentication settings as needed.

## Fresh database initialization

Run from the repository root using Bash.
The target database must not already exist.

```bash
set -e
createdb music_connection_engine

psql -X -v ON_ERROR_STOP=1 --single-transaction \
    -d music_connection_engine \
    -f database/schema.sql

for migration in database/migrations/*.sql; do
    psql -X -v ON_ERROR_STOP=1 --single-transaction \
        -d music_connection_engine \
        -f "$migration"
done
```

This creates the empty database schema. It does not populate
the musical catalog.

Do not replay the base schema over an existing populated database.

## Database connection verification

```bash
python -m database.connection
```

## Create a backup

Pause catalog ingestion before creating a presentation
checkpoint.

```bash
mkdir -p backups
backup="backups/catalog_$(date +%Y%m%d_%H%M%S).dump"

pg_dump -Fc \
    -d music_connection_engine \
    -f "$backup"

shasum -a 256 "$backup" > "$backup.sha256"
pg_restore -l "$backup" > "$backup.toc"
```

## Restore the populated database

The following example restores into a new database rather
than overwriting the existing catalog.

The backup file must be available locally.

```bash
backup="backups/presentation_baseline_20261202_160908.dump"

shasum -a 256 -c "$backup.sha256"

createdb -T template0 music_connection_engine_restored

pg_restore \
    --exit-on-error \
    --single-transaction \
    --no-owner \
    --no-privileges \
    -d music_connection_engine_restored \
    "$backup"

export DB_NAME=music_connection_engine_restored
```

The baseline backup is stored locally and excluded from Git.
Its inclusion in any distributed project package requires
separate review of source licensing and redistribution rights.

## Verified recovery checkpoint

- Date: December 2, 2026
- Archive size: approximately 656 MB
- SHA-256 verification: passed
- Isolated restoration: passed
- Table-level row count comparison: exact match
- Constraint and index count comparison: exact match

## Verified schema reconstruction

A fresh database initialized using the base schema and
migrations 001 through 022 matched the inspected live schema
inventory for tables, columns, constraints, indexes and views.

Migration 022 also passed a repeated execution test.

These checks do not establish equivalence of every PostgreSQL
configuration property, ownership setting or individual data row.

## Reproducing the populated catalog

Exact catalog reconstruction through ingestion requires the
corresponding source snapshots, selection manifests, review
decisions and enrichment configurations.

Full end-to-end re-ingestion has not been independently
demonstrated as part of the presentation baseline verification.

The verified backup is the established recovery method.

## Final schema reconstruction validation

On December 16, 2026, the base schema and all 26 numbered
migrations executed successfully in an isolated PostgreSQL
18.3 database.

The reconstructed schema contained 60 public tables,
matching the live catalog's public table count.

This verifies fresh schema initialization and migration
execution. It does not independently verify full data
reconstruction or complete structural equivalence.

The populated catalog was not modified.

See [final schema reconstruction results](final_evaluation/schema_reconstruction.json).
