# Musical Connection Engine

The Musical Connection Engine is a music discovery and research
platform that explores connections between artists, albums,
recordings, genres, instruments, musical works, geography,
and historical contexts.

The project emphasizes explainable discovery, allowing musical
relationships to be explored through multiple forms of evidence
rather than relying exclusively on opaque recommendation scores.

## Technology

- Python
- PostgreSQL
- Flask
- NumPy, SciPy, pandas and scikit-learn
- JavaScript
- pytest

## Catalog baseline

As of December 2, 2026:

| Entity | Count |
|---|---:|
| Artists | 18,699 |
| Albums | 71,237 |
| Recordings | 785,550 |
| Music credits | 1,226,958 |
| Genres | 2,227 |
| Instruments | 1,063 |
| Historical entities | 24,653 |
| Musical works | 190,314 |

## Getting started

Create a Python virtual environment and install dependencies:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
```

Configure PostgreSQL using the instructions in
[Database Setup](docs/database_setup.md).

Launch the local development application:

```bash
python -m flask --app app.main run
```

Open http://127.0.0.1:5000 in a browser.

## Testing

```bash
python -m pytest tests -q
```

To include opt-in database integration tests:

```bash
MCE_RUN_DB_TESTS=1 python -m pytest tests -q
```

The December 2, 2026 verification run completed with
1,896 passing tests.

## Documentation

- [Database architecture](docs/database_architecture.md)
- [Database setup and recovery](docs/database_setup.md)
- [Data sources and attribution](docs/data_sources.md)
- [Verified data baseline](docs/data_baseline.md)

## Project status

This project is an academic research prototype.

The catalog foundation has undergone structural integrity,
provenance, performance, schema reconstruction and backup
recovery verification.

External source coverage is incomplete and varies between
artists, albums and recordings. Missing evidence should not
be interpreted as evidence that a relationship does not exist.
