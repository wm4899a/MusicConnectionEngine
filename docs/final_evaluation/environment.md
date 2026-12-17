# Verified Reference Environment

Verification date: December 16, 2026.

| Technology | Version |
|---|---|
| Python | 3.14.3 |
| PostgreSQL | 18.3 |
| Flask | 3.1.3 |
| psycopg | 3.3.6 |
| psycopg-binary | 3.3.6 |
| NumPy | 2.5.4 |
| SciPy | 1.18.1 |
| scikit-learn | 1.9.1 |
| pandas | 3.1.1 |
| NetworkX | 3.7 |
| librosa | 1.0.1 |
| requests | 2.34.2 |
| pytest | 9.1.1 |
| coverage | 7.18.0 |
| DuckDB | 2.0.1 |
| sentence-transformers | 6.3.0 |
| PyTorch | 2.15.0 |
| Transformers | 5.26.0 |
| Git | 2.52.0 |

## Verification

- Python dependency consistency: passed (`python -m pip check`).
- PostgreSQL connection: verified.
- Full database-enabled automated test suite: 2,883 passed.
- Final catalog: 101,280 albums and 887,337 recordings.
- Evaluation environment: local development.
- Independent fresh-environment installation: not yet verified.

The recorded direct dependency versions are available in
[requirements-reference.txt](../../requirements-reference.txt).
Optional lyrical-analysis dependencies are documented in
[requirements-lyrics.txt](../../requirements-lyrics.txt).

Exact catalog reproduction requires the corresponding
source data, acquisition records and enrichment decisions,
or an authorized populated database backup. The database
backup is not distributed in Git.
