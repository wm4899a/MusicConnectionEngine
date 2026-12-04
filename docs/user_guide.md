# Musical Connection Engine — User Guide

## Overview

The Musical Connection Engine supports three complementary
forms of musical discovery:

- Record Shop: accessible catalog exploration.
- Musical Atlas: historical, geographical and relational discovery.
- Connection Lab: adjustable computational experiments.

These interfaces share the same prepared musical catalog.

## Record Shop

Start at the application homepage.

Users can search for artists, albums, genres and geographical
areas or browse the catalog directly.

Artist browsing supports alphabetical filtering using stored
sort names, country filtering and configurable pagination.

Album pages provide available:

- Cover artwork and release information.
- Liner notes and source attribution.
- Track titles, durations and estimated audio characteristics.
- Genre and instrument associations.
- Musical personnel and documented lineage.
- Explainable album recommendations.

### Recommendation modes

Closest connections:
Ranks records without an artist diversity cap.

Balanced discovery:
Allows up to two recommendations per credited artist.

Broad discovery:
Allows at most one recommendation per credited artist.

Users can exclude albums sharing credited artists with the
reference record.

## Musical Atlas

The Atlas provides five interconnected perspectives.

### Time

Explore releases across individual years and historical periods.
Counts represent the available catalog, not total historical
music production.

### Geography

Explore countries and more specific geographical areas.
Artist associations may represent birthplace, formation,
residence or other documented location relationships.

These associations do not necessarily identify recording locations.

### History

Browse reviewed historical contexts and associated artists.

Expand evidence explanations to distinguish direct documented
associations from geographical and temporal contextual matches.

Historical recommendations use shared contexts, evidence
strength and specificity.

### Evolution

Explore genre families, parent-child relationships and
documented genre associations.

Genre relationships represent available ontology evidence,
not a complete universal classification of music.

### People

Explore artist networks and documented connection paths.

Users can adjust network depth and select relationship categories,
including shared albums, recordings, releases, musical works
and documented artist relationships.

Network searches are bounded. A missing path does not establish
that no relationship exists.

## Connection Lab

Select a reference album directly in the laboratory or
navigate from an album page.

Adjust seven connection dimensions:

| Dimension | Default weight |
|---|---:|
| Genre | 30% |
| Instrumentation | 15% |
| Audio | 25% |
| Personnel | 10% |
| Composition | 10% |
| Geography | 5% |
| Historical context | 5% |

Weights are automatically normalized.

Setting a dimension to zero excludes it from the ranking.
At least one dimension must have a positive weight.

### Experimental presets

- Default
- Sound
- People and works
- Genre
- History and place

Presets are manually defined exploratory configurations,
not learned user preferences.

### Running experiments

1. Select a reference record.
2. Choose a preset or adjust individual weights.
3. Configure recommendation count and artist diversity.
4. Run the experiment.
5. Inspect the recommendations and supporting explanations.

Each experiment recalculates rankings across the available catalog.

### Pairwise comparisons

Select a second album from search results or recommendations.

The comparison reports:

- Observed connection strength.
- Evidence coverage.
- Final ranking score.
- Normalized dimension weights.
- Individual dimension similarities.
- Dimension-level ranking contributions.

Changing experimental weights invalidates previously displayed
results.

## Interpreting scores

For each dimension, the ranking contribution equals:

    normalized weight * evidence coverage * similarity

The final ranking score is the sum of these contributions.

When comparable evidence exists:

    ranking score = observed strength * evidence coverage

Missing information is distinguished from observed dissimilarity.

Scores are not probabilities, statistical confidence estimates
or proof of causal musical influence.

See connection_engine.md for the complete mathematical methodology.

## My Crates

Users can organize discoveries into personal record collections.

Crates and notes are stored locally in the browser.
They are not synchronized across devices or accounts.

Clearing browser site data removes these collections.

## Limitations

The application is a local academic research prototype.

External artwork may be unavailable. Historical and audio
coverage varies across the catalog.

Documented relationships, calculated similarity and contextual
association must be interpreted separately.

Production deployment, concurrent-user load testing and
exhaustive browser verification remain outside the verified
presentation scope.
