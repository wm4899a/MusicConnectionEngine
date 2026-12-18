# Musical Connection Engine

**A record of the world.**

The Musical Connection Engine is an explainable music discovery
and research platform that explores the interconnectedness of
music, people, geography, culture and history.

Rather than relying exclusively on opaque recommendation scores,
the platform combines multiple forms of musical evidence and allows
users to investigate why particular records and artists are connected.

## Live demonstration

**[Launch the Musical Connection Engine](https://musical-connection-engine.onrender.com)**

The hosted capstone demonstration was deployed on December 18, 2026.
No local installation is required to explore the application.

- Research release: `capstone-final-v1.0`
- Hosted implementation: `deploy/capstone`
- Hosting: Render web service and managed PostgreSQL
- Access: academic demonstration through a public HTTPS interface

See [Hosted deployment](docs/deployment.md) for architecture,
configuration, data availability and deployment limitations.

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

### Thematic Discovery

- Explore recordings through lyrical themes and semantic similarity.
- Filter discoveries by musical and historical characteristics.
- Investigate recording-level insights and supporting information.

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

## Final catalog

Verified December 16, 2026.

| Entity | Count |
|---|---:|
| Artist identities | 28,527 |
| Albums | 101,280 |
| Recordings | 887,337 |
| Musical credits | 1,494,362 |
| Genres | 2,227 |
| Genre relationships | 3,785 |
| Instruments | 1,063 |
| Musical works | 205,492 |
| Historical entities | 24,659 |
| Historical statements | 109,068 |
| Musical lineage relationships | 121,951 |
| Lyrical semantic profiles | 125,065 |
| Recording audio feature records | 291,527 |
| Database tables | 60 |

The PostgreSQL database occupies approximately 5.74 GiB.

Source: [Final catalog inventory](docs/final_evaluation/catalog_inventory.json).

The catalog integrates information from MusicBrainz,
Wikidata, Wikipedia, AcousticBrainz, WASABI and lyrical
data sources. Album artwork is retrieved from Cover Art
Archive when available.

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

For the verified reference Python environment, install
the recorded direct dependency versions:

```bash
python -m pip install -r requirements-reference.txt
```

Optional lyrical acquisition and analysis dependencies
are documented in `requirements-lyrics.txt`.

The complete populated database is not distributed through
Git. Schema reconstruction and catalog recovery requirements
are described in [Database setup and recovery](docs/database_setup.md).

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

## Final evaluation

The final recommendation evaluation used a stratified
sample of 48 reference albums from a catalog of 101,280 albums.

| Model | Query coverage |
|---|---:|
| Genre only | 54.17% |
| Musical hybrid | 62.50% |
| Unified without geography | 64.58% |
| Full unified model | 83.33% |

The full unified model returned recommendations for
14 additional reference queries compared with genre-only discovery.

Artist diversity constraints reduced the dominant artist
share from 38.25% to 19.00% with a maximum of two albums
per artist, while retaining 99.46% of the unrestricted ranking score.

Additional historical enrichment identified supported
historical evidence for 7,922 albums across 29 contexts.

These results establish discovery coverage and mathematical
properties, not statistically generalizable user satisfaction.

### Reproduction

Run the principal comparative experiments against a prepared catalog:

```bash
python -m scripts.evaluate_connections

python -m scripts.evaluate_unified_connections \
    --output /tmp/unified_connections.json

python -m scripts.evaluate_album_history

python -m scripts.evaluate_album_history \
    --recover-temporal-conflicts
```

See the [final evaluation records](docs/final_evaluation/)
and [earlier recommendation evaluation](docs/recommendation_evaluation.md)
for experimental results, methodology and limitations.

## Testing

Run the standard automated test suite:

```bash
python -m pytest tests -q
```

Include database integration tests against a prepared local catalog:

```bash
MCE_RUN_DB_TESTS=1 python -m pytest tests -q -rs
```

### Final verified results

December 16, 2026:

| Verification | Result |
|---|---:|
| Automated tests passed | 2,883 |
| Automated test failures | 0 |
| Tests skipped | 0 |
| Full test suite runtime | 5.20 seconds |
| Duplicate artist external identifiers | 0 |
| Missing artist names | 0 |
| Orphaned references across five audited relationships | 0 |
| Mean sampled recommendation scoring time | 13 ms |
| Recommendation engine initialization | 7.867 seconds |

Performance measurements were collected locally.
They do not establish production scalability, exhaustive
browser coverage or recommendation accuracy.

## Documentation

- [Hosted deployment](docs/deployment.md)
- [Database architecture](docs/database_architecture.md)
- [Database setup and recovery](docs/database_setup.md)
- [Data sources and attribution](docs/data_sources.md)
- [Original data baseline](docs/data_baseline.md)
- [Final evaluation records](docs/final_evaluation/)
- [Verified software environment](docs/final_evaluation/environment.md)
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
- The application is deployed for academic demonstration.
  Production-scale concurrent-user testing has not been performed.
- Hosted thematic search uses bounded candidate reranking.

Missing information should not be interpreted as evidence
that a relationship does not exist.

## AI-assisted development

Generative AI tools were used to assist with research,
development planning, programming, debugging, testing,
analysis and documentation. Reported evaluation results
were obtained from execution of the project's tests and
evaluation scripts against the prepared local catalog.

## Project status

The December 2026 capstone implementation includes the verified
database foundation, unified connection engine, experimental
evaluation, interactive record shop, Musical Atlas and
Connection Lab.

The project is intended as a foundation for continued research
into explainable, historically informed musical discovery.
