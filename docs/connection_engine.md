# Musical Connection Engine

## Purpose

The Musical Connection Engine supports explainable,
multidimensional discovery across a global album catalog.

It distinguishes numerical similarity from documented
relationships and preserves evidence supporting each
connection.

## Architecture

| Module | Responsibility |
|---|---|
| ml/genre_features.py | Genre ontology and specificity |
| ml/album_hybrid_similarity.py | Genre and instrument similarity |
| ml/album_sonic_similarity.py | Audio similarity and coverage |
| ml/musical_evidence.py | Personnel and composition overlap |
| ml/geographical_features.py | Artist country associations |
| ml/album_historical_features.py | Historical context projection |
| ml/connection_scoring.py | Unified mathematical scoring |
| ml/unified_album_engine.py | Ranking and explanations |
| ml/connection_labels.py | Human-readable evidence labels |
| app/musical_lineage.py | Documented recording and work relationships |
| app/unified_connections.py | Unified recommendation API |

## Connection Dimensions

### Genre

Genre features are expanded using hierarchical and
influence relationships.

Direct genres receive weight 1.0. Hierarchical ancestors
receive weights of 0.5 raised to their shortest hierarchy
distance. Direct influence associations receive weight 0.25.

The strongest association is retained when multiple
expansion paths reach the same feature.

Catalog-specific inverse document frequency weighting
reduces the influence of broadly represented genres.

Expanded feature vectors are L2-normalized and compared
using cosine similarity.

### Instrumentation

Instrument features include directly credited instruments
and immediate hierarchical parent associations.

Direct instruments receive weight 1.0 and inherited
parent associations receive weight 0.35.

Similarity is calculated using cosine similarity.

### Audio

Audio profiles contain six numerical features:

- Median tempo.
- Mean danceability.
- Mean onset rate.
- Mean loudness.
- Mean dynamic complexity.
- Major-scale fraction.

An album requires BPM coverage of at least 50% of its
associated recordings to qualify for audio comparison.

For a shared feature f:

    similarity_f = exp(-abs(x_f - y_f) / scale_f)

Feature scales are based on catalog interquartile ranges,
with a fallback scale of one for insufficient variation.

Observed audio similarity is the mean similarity across
shared features.

Audio evidence coverage is the number of shared features
divided by six.

Missing audio features are not treated as zero-valued
measurements.

### Personnel

Personnel similarity compares sets of credited musical
contributors using Jaccard similarity.

    J(A, B) = |A intersection B| / |A union B|

Primary recording artist credits are excluded from this
dimension. Supporting roles include instrumentalists,
vocalists, producers, arrangers and other musical roles.

Explanations preserve shared artist identities and
their respective credited roles.

### Composition

Composition similarity uses Jaccard overlap between
sets of musical works associated with album recordings.

Shared compositions can connect different interpretations
of the same musical work.

### Geography

Geographical similarity uses Jaccard overlap between
stored country associations of credited album artists.

This measures shared country associations, not physical
distance, recording location or cultural similarity.

### History

Historical evidence is projected from credited artists
onto albums.

For each historical context, the strongest associated
artist evidence weight is retained.

Historical similarity is calculated as:

    H(A, B) = sum(A_c * B_c) / sum(max(A_c, B_c))

Evidence weights retain the specificity adjustment
of the existing artist historical model.

Historical explanations retain supporting artist
identities and original evidence records.

Inherited context does not establish album participation,
temporal alignment or causal historical influence.

## Unified Scoring

Let:

- w_i = normalized importance of dimension i.
- s_i = observed similarity for dimension i.
- e_i = comparable evidence coverage for dimension i.

Observed connection strength:

    S = sum(w_i * e_i * s_i) / sum(w_i * e_i)

Evidence coverage:

    E = sum(w_i * e_i)

Final ranking score:

    R = sum(w_i * e_i * s_i)

When comparable evidence exists:

    R = S * E

Each dimension contributes:

    contribution_i = w_i * e_i * s_i

The individual contributions reconstruct the ranking score.

Missing similarities are represented as null in API
responses. Missing evidence contributes zero to ranking
without asserting that the albums are dissimilar.

If no enabled dimension has comparable evidence,
observed strength is null and ranking score is zero.

Evidence coverage measures weighted comparable metadata,
not statistical confidence.

## Default Weights

| Dimension | API key | Weight |
|---|---|---:|
| Genre | genre | 30% |
| Instrumentation | instrument | 15% |
| Audio | audio | 25% |
| Personnel | personnel | 10% |
| Composition | works | 10% |
| Geography | geography | 5% |
| History | history | 5% |

Weights are configurable heuristic parameters rather
than empirically optimized or learned parameters.

Explicit custom weight mappings disable omitted dimensions.
All supplied weights are normalized to sum to one.

## Recommendation Selection

Recommendations are ranked by descending positive
connection score.

The reference album is excluded.

Equal scores retain deterministic catalog ordering.

Optional artist exclusion prevents recommendations
sharing exact credited identities with the reference.

Optional artist diversity constraints limit how many
recommended albums share a credited artist identity.

These constraints change candidate selection without
changing the mathematical connection scores.

## API Reference

### Album recommendations

GET /api/connections/albums/{album_id}/recommendations

Parameters:

| Parameter | Default | Valid values |
|---|---|---|
| limit | 10 | Integer 1-20 |
| different_artist | 1 | 0 or 1 |
| max_per_artist | Omitted | Integer 1-20 |
| weight_genre | Default model | Finite nonnegative number |
| weight_instrument | Default model | Finite nonnegative number |
| weight_audio | Default model | Finite nonnegative number |
| weight_personnel | Default model | Finite nonnegative number |
| weight_works | Default model | Finite nonnegative number |
| weight_geography | Default model | Finite nonnegative number |
| weight_history | Default model | Finite nonnegative number |

If any explicit weights are supplied, omitted weights
become zero. At least one weight must be positive.

Example requests:

    /api/connections/albums/9339/recommendations

    /api/connections/albums/9339/recommendations?max_per_artist=2

    /api/connections/albums/9339/recommendations?weight_audio=3&weight_genre=1

### Pairwise comparison

GET /api/connections/albums/{album_id}/compare/{candidate_id}

Supports the same weight parameters but does not accept
recommendation selection parameters.

### HTTP responses

- 200: Successful comparison or recommendation request.
- 400: Invalid, duplicate or unsupported parameters.
- 404: Unknown reference or candidate album.

A valid album with insufficient evidence returns an
empty recommendation list rather than an error.

## Explanation Contract

Each recommendation or comparison contains:

- Reference album identifier.
- Candidate album identifier and title.
- Credited artist identifiers and names.
- Observed connection strength.
- Evidence coverage.
- Ranking score.
- Seven dimension-specific explanation objects.

Each dimension contains:

- similarity
- evidence_coverage
- available
- weight
- ranking_contribution
- details

Details preserve feature-level explanations, shared
identities, credited roles and historical provenance.

Genre, instrument, artist, composition and country labels
are loaded during model initialization.

Missing labels remain null. Identifiers remain available.

The frontend should distinguish unavailable evidence
from zero similarity and avoid presenting a connection
score as a probability or confidence percentage.

## Computational Design

Sparse matrices represent categorical evidence.
Audio profiles use a compact numerical matrix.

The engine scores one reference album against the catalog
without constructing a dense all-pairs similarity matrix.

Detailed explanations are generated for selected
recommendations or requested album comparisons.

The Flask application caches the model per process.

## Evaluation

See recommendation_evaluation.md for empirical results,
diversity benchmarks, qualitative relevance assessment
and methodological limitations.

## Scope

The current engine provides album-level discovery.

Documented musical lineage and relationship networks
remain distinct from inferred numerical similarity.

Future work includes richer geographical relationships,
expanded historical evidence, additional audio features,
recording-level discovery and broader independent
recommendation evaluation.
