# Testing and Verification

## Verified Baseline

Date: December 3, 2026

| Metric | Result |
|---|---:|
| Automated tests | 2,144 passing |
| Test files | 114 |
| Overall combined statement and branch coverage | 64% |
| Machine learning coverage | 81% |
| Application coverage | 87% |
| Unified scoring coverage | 100% |
| Unified album engine coverage | 93% |
| Unified recommendation API coverage | 97% |
| Combined core engine coverage | 95% |
| Genre feature engineering coverage | 100% |
| Catalog exploration coverage | 95% |
| Artist discovery route coverage | 71% |
| Test runtime without coverage | 2.30 seconds |
| Test runtime with coverage | 2.49 seconds |
| Live application integration checks | 23/23 successful |

## Running Tests

Install development dependencies:

    python -m pip install -r requirements-dev.txt

Run the standard test suite:

    python -m pytest tests -q

Run tests including database-dependent checks:

    MCE_RUN_DB_TESTS=1 python -m pytest tests -q

## Measuring Coverage

    MCE_RUN_DB_TESTS=1 python -m coverage run --branch --source=app,ml,data_pipeline,database -m pytest tests -q

    python -m coverage report --show-missing

## Reproducing Recommendation Evaluation

    python -m scripts.evaluate_connections

The evaluation runner reproduces six recommendation
configurations using 48 stratified reference albums,
a fixed random seed of 42, and ten recommendations
per query.

The output records sampled album identifiers,
query coverage, recommendation availability,
artist diversity, evidence coverage, candidate
metadata completeness, and ranking score retention.

Reproduction requires the corresponding catalog baseline
and compatible software dependencies.

See connection_evaluation_results.json for the
recorded quantitative evaluation results.

## Additional Verification

Separate live diagnostic experiments verified:

- Database integrity and backup restoration.
- Catalog-scale recommendation performance.
- Mathematical score symmetry.
- Dimension-level explanation reconstruction.
- Historical evidence provenance.
- Strict JSON serialization.
- Configurable connection weights.
- Artist diversity constraints.
- Human-readable evidence labels.
- Existing sonic API compatibility.

## Limitations

Automated coverage does not establish correctness
for every possible input.

Some database loading functions were verified
through separate live diagnostic experiments.

Legacy modules and discovery routes have lower
automated coverage.

Selected browser workflows have been manually verified,
including album discovery, the Connection Lab, pairwise
comparisons, historical context browsing and Atlas navigation.

Exhaustive browser acceptance testing and automated
JavaScript coverage have not been completed.

Live application checks verified successful HTTP responses
against the prepared local database. They do not independently
establish correctness of every rendered interaction.

The human relevance evaluation was preliminary,
non-blinded, and conducted by one developer-reviewer.

Production concurrency and deployment performance
have not been evaluated.
