# Capstone Research Summary

Date: December 3, 2026

## Central Research Question

How can heterogeneous musical, geographical and historical
evidence be integrated into an explainable music discovery
system when the available information is incomplete?

## Principal Contributions

1. An integrated relational musical research catalog containing
   18,699 artists, 71,237 albums and 785,550 recordings.

2. A seven-dimensional, configurable connection model that
   distinguishes observed similarity from evidence coverage.

3. A sparse computational architecture supporting catalog-wide
   album ranking and dimension-level explanations.

4. An experimentally evaluated recommendation selection mechanism
   balancing connection scores and artist diversity.

5. An interactive research platform consisting of the Record
   Shop, Musical Atlas and Connection Lab.

## Principal Findings

### Multidimensional Discovery

Across 48 stratified reference albums, query coverage
increased from 60.42% for genre-only discovery to 83.33%
for the full unified model.

The number of distinct recommended albums increased
from 260 to 389.

These findings demonstrate broader recommendation
availability, not proven relevance superiority.

### Artist Diversity

Balanced discovery reduced dominant artist share
from 39.67% to 19.42%, retaining 99.79% of ranking score.

Query coverage and recommendation counts remained unchanged.

### Preliminary Relevance

Twelve selected recommendations received a mean
human relevance rating of 4.67 out of 5.

The assessment was selective, non-blinded and conducted
by one developer-reviewer.

### Metadata Availability

Recommended albums averaged 4.125 available connection
dimensions compared with 2.718 across the catalog.

This suggests potential metadata availability bias.
The underlying causes have not been isolated.

### Computational Performance

Sampled recommendation latency had a median of 11.84 ms
following model initialization.

The mathematical evaluation verified 296 recommendation
explanations and 2,072 individual dimension checks.

Final system verification included 2,144 passing automated
tests, 95% combined core engine coverage and 23 successful
live application integration checks.

## Research Limitations

- Default weights are heuristic rather than learned.
- Metadata coverage is incomplete and uneven.
- Historical evidence is limited to reviewed contexts.
- Geography alone does not establish musical similarity.
- Contextual associations do not establish causal influence.
- Human relevance evaluation is not independently validated.
- The stratified evaluation is not population representative.
- Production scalability has not been established.
- Full catalog reconstruction through ingestion remains unverified.
- Exhaustive browser acceptance testing remains incomplete.

## Conclusion

The Musical Connection Engine demonstrates the feasibility
of explainable, evidence-aware and multidimensional musical
discovery at the scale of the prepared research catalog.

The evaluation indicates that combining additional forms
of evidence expands recommendation availability and that
artist diversity constraints can substantially reduce
concentration while preserving mathematical connection scores.

Further research should investigate metadata bias, empirical
weight optimization, independent relevance assessment and
richer historical and recording-level connections.

## Supporting Documentation

- data_baseline.md
- database_architecture.md
- database_setup.md
- data_sources.md
- connection_engine.md
- recommendation_evaluation.md
- connection_evaluation_results.json
- testing.md
- user_guide.md
