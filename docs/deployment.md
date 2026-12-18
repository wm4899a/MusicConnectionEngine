# Hosted Deployment

Deployed December 18, 2026.

Website: https://musical-connection-engine.onrender.com

## Architecture

The academic demonstration uses a Render web service connected
to managed PostgreSQL through Render's private network.

| Component | Configuration |
|---|---|
| Web application | Python 3.14.3, Flask, Gunicorn |
| Web compute | 1 CPU, 2 GB RAM |
| Database | PostgreSQL 18.7 |
| Database compute | 0.5 CPU, 1 GB RAM |
| Database storage | 10 GB |
| Vector search | PostgreSQL pgvector |
| Semantic model | intfloat/multilingual-e5-small |

## Deployment configuration

Repository branch: deploy/capstone

Build command:

    bash scripts/render-build.sh

Start command:

    bash scripts/render-start.sh

The DATABASE_URL environment variable contains the internal
database connection URL for a dedicated read-only application role.
Credentials and database dumps are excluded from Git.

The numerical computation thread count is restricted to one
to accommodate the hosted CPU resources.

## Hosted catalog

| Entity | Count |
|---|---:|
| Artist identities | 28,527 |
| Albums | 101,280 |
| Recordings | 887,337 |
| Musical credits | 1,494,362 |
| Lyrical semantic profiles | 125,065 |

The hosted database preserves the core musical catalog and the
lyrical profiles selected for the academic demonstration.
Unverified lyrical records and WASABI data tables were not populated
in the hosted database. Redistribution of the complete research
database is not implied by this deployment.

## Memory-efficient thematic discovery

Loading all song and section embeddings into application memory
would require approximately 1.5 GiB for the raw float32 vectors
alone, before Python objects and transformer model overhead.

The hosted implementation therefore stores song-level embeddings
in a PostgreSQL vector-search table. It retrieves up to 1,000
candidates and reranks them using song-level and section-level
semantic similarity.

The hosted song index contains 125,065 recordings and occupies
approximately 199 MB.

This approach preserves corpus-wide candidate discovery while
reducing application memory demands. Bounded candidate reranking
does not guarantee the same ordering as exhaustive section-level
comparison.

## Verification

The deployed application was manually checked for:

- Catalog search and album details.
- Explainable album recommendations.
- Thematic discovery.
- Connection Lab weight adjustments.
- Country and regional exploration.
- Historical context exploration.

Initial model loading can take longer than subsequent requests.
These checks establish demonstrated functionality, not
production-scale performance or concurrent-user capacity.

The original research evaluation remains associated with the
capstone-final-v1.0 release and its prepared local catalog.
