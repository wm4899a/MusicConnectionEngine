# Musical Connection Engine

**A record of the world.**

The Musical Connection Engine is an explainable music discovery
and research platform that explores the interconnectedness of
music, people, geography, culture and history.

Rather than relying exclusively on opaque recommendation scores,
the platform combines multiple forms of musical evidence and allows
users to investigate why particular records and artists are connected.

## Features

### Record Shop

- Search and browse artists, albums and genres.
- Explore album artwork, liner notes and track listings.
- Investigate musical characteristics, instruments and personnel.
- Follow documented recording and composition relationships.
- Discover connected albums through explainable recommendations.
- Organize discoveries into browser-local record crates.

### Musical Atlas

- Explore music across years and decades.
- Discover artists through countries, regions and local areas.
- Investigate historical movements and musical events.
- Examine genre families, evolution and influence relationships.
- Explore documented artist networks and connection paths.

### Connection Lab

Experiment with seven independently adjustable dimensions:

1. Genre
2. Instrumentation
3. Audio characteristics
4. Musical personnel
5. Composition
6. Geography
7. Historical context

The laboratory supports catalog-wide recommendations,
normalized connection weights, discovery presets, artist
diversity controls and pairwise album comparisons.

Each comparison distinguishes observed similarity,
available evidence and contributions to the final ranking.

## Technology

| Component | Technology |
|---|---|
| Backend | Python, Flask |
| Database | PostgreSQL |
| Numerical computation | NumPy, SciPy |
| Machine learning | scikit-learn |
| Data processing | pandas |
| Frontend | HTML, CSS, JavaScript, Jinja |
| Visualization | D3.js |
| Testing | pytest, coverage |

## Catalog baseline

Verified December 2, 2026.

| Entity | Count |
|---|---:|
| Artists | 18,699 |
| Albums | 71,237 |
| Recordings | 785,550 |
| Music credits | 1,226,958 |
| Genres | 2,227 |
| Genre relationships | 3,785 |
| Instruments | 1,063 |
| Musical works | 190,314 |
| Historical entities | 24,653 |
| Historical statements | 109,068 |
| Musical lineage relationships | 121,951 |
| Distinct artist country codes | 193 |

The catalog integrates information from MusicBrainz,
Wikidata, Wikipedia, AcousticBrainz and WASABI.
Album artwork is retrieved from Cover Art Archive
when available.

See [Data sources and attribution](docs/data_sources.md)
for provenance and source-specific considerations.

## Getting started

Create a Python virtual environment and install dependencies:

    python -m venv .venv
    source .venv/bin/activate
    python -m pip install -r requirements-dev.txt

Configure PostgreSQL and prepare the database using
[Database setup and recovery](docs/database_setup.md).

Launch the local development application:

    python -m flask --app app.main run

Open http://127.0.0.1:5000 in a browser.

The complete research catalog requires the prepared database.
Initializing the schema alone does not populate the catalog.

## Mathematical methodology

The unified album connection model combines dimension-level
similarity, evidence availability and normalized user-selected
weights.

The ranking score is the sum of the seven weighted,
evidence-adjusted similarity contributions.

The system distinguishes:

- Observed connection strength.
- Evidence coverage.
- Final ranking score.
- Individual dimension contributions.

Missing evidence is not treated as observed dissimilarity.
However, incomplete evidence reduces the ranking contribution.

The complete methodology is documented in
[Connection engine](docs/connection_engine.md).

## Evaluation

The recommendation model has undergone:

- Stratified catalog sampling.
- Model ablation comparisons.
- Recommendation diversity evaluation.
- Explanation consistency verification.
- Preliminary qualitative evaluation.
- Local performance measurement.

See [Recommendation evaluation](docs/recommendation_evaluation.md)
for experimental results, methodology and limitations.

## Testing

Run the standard automated test suite:

    python -m pytest tests -q

Include opt-in database integration tests:

    MCE_RUN_DB_TESTS=1 python -m pytest tests -q

### Latest verified results

December 3, 2026:

| Verification | Result |
|---|---:|
| Automated tests passed | 2,144 |
| Automated test failures | 0 |
| Local test suite runtime | 2.30 seconds |
| Live application integration checks | 23/23 |

Live integration checks verified successful server responses
against the prepared local database.

These results do not establish exhaustive browser coverage,
production scalability or recommendation accuracy.

## Documentation

- [Database architecture](docs/database_architecture.md)
- [Database setup and recovery](docs/database_setup.md)
- [Data sources and attribution](docs/data_sources.md)
- [Verified data baseline](docs/data_baseline.md)
- [Connection engine methodology](docs/connection_engine.md)
- [Recommendation evaluation](docs/recommendation_evaluation.md)
- [Testing methodology](docs/testing.md)
- [Application user guide](docs/user_guide.md)

## Limitations

This project is an academic research prototype.

- Source coverage varies across artists, albums, regions and eras.
- Audio characteristics are computational estimates.
- Historical evidence remains limited to reviewed associations.
- Geographical associations do not establish recording locations.
- Shared characteristics do not establish causal musical influence.
- Recommendation scores are not probabilities.
- Artwork availability depends on external source coverage.
- Record crates are stored locally in the browser.
- The application has not undergone production deployment
  or concurrent-user load testing.

Missing information should not be interpreted as evidence
that a relationship does not exist.

## Project status

The December 2026 capstone implementation includes the verified
database foundation, unified connection engine, experimental
evaluation, interactive record shop, Musical Atlas and
Connection Lab.

The project is intended as a foundation for continued research
into explainable, historically informed musical discovery.
