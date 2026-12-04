# Musical Connection Engine — Recommendation Evaluation

Evaluation date: December 3, 2026

## Evaluation Objectives

- Verify mathematical correctness and explainability.
- Assess computational performance at catalog scale.
- Compare recommendation methodologies.
- Investigate evidence availability and metadata bias.
- Improve artist diversity.
- Conduct preliminary human relevance assessment.

## Catalog and Mathematical Architecture

The evaluated catalog contains 71,237 albums.

Seven connection dimensions:

| Dimension | Default weight | Method |
|---|---:|---|
| Genre | 30% | Ontology-aware cosine similarity |
| Instrumentation | 15% | Hierarchical cosine similarity |
| Audio | 25% | Evidence-adjusted exponential similarity |
| Personnel | 10% | Jaccard similarity |
| Composition | 10% | Jaccard similarity |
| Geography | 5% | Country association Jaccard similarity |
| History | 5% | Evidence-weighted historical similarity |

The ranking score is the sum of normalized dimension
weights multiplied by observed similarity and comparable
evidence coverage.

Observed connection strength, evidence coverage, and
ranking score are reported separately.

Default weights are configurable heuristic parameters,
not learned or empirically optimized parameters.

## Evidence Availability

| Available dimensions | Albums |
|---|---:|
| 0 | 782 |
| 1 | 20,338 |
| 2 | 15,625 |
| 3 | 12,110 |
| 4 | 11,020 |
| 5 | 6,846 |
| 6 | 4,246 |
| 7 | 270 |

- Albums with supported evidence: 70,455 (98.90%).
- Mean available dimensions: 2.718.
- Geography-only albums: 19,770.
- Albums with approved inherited historical evidence: 890.

Evidence availability does not guarantee relevant
cross-artist recommendations.

## Computational and Mathematical Verification

| Metric | Result |
|---|---:|
| Model initialization | 3.959 seconds |
| Median recommendation latency | 11.84 ms |
| Maximum sampled latency | 16.73 ms |
| Verified recommendation explanations | 296 |
| Individual dimension checks | 2,072 |
| Historical-only recommendations verified | 25 |
| Serialization errors | 0 |
| Initial API request | 3.707 seconds |
| Sampled cached API requests | Approximately 12–15 ms |
| Passing project tests | 2,067 |

Verified properties include symmetry, contribution
reconstruction, configurable weights, missing-evidence
handling, exact artist identity exclusion, and historical
provenance preservation.

Performance results represent local sampled execution,
not production load testing.

## Preliminary Comparative Evaluation

Four reference albums were evaluated using genre-only,
legacy sonic hybrid, and unified recommendation models.

| Reference album | Unified discoveries absent from both baselines |
|---|---:|
| Kind of Blue | 0 |
| Head Hunters | 1 |
| Remain in Light | 1 |
| Blue | 1 |

The unified engine retained 16 of the 20 legacy sonic
hybrid top-five recommendations while changing ranking
order and introducing additional connections.

Novel recommendations are not necessarily more relevant.

## Stratified Ablation Study

- Reference queries: 48.
- Evidence strata: 6.
- Samples per stratum: 8.
- Maximum recommendations: 10.
- Random seed: 42.
- Exact credited artist exclusion enabled.

All configurations used the unified scoring methodology.

| Model | Query coverage | Mean results | Distinct albums | Dominant artist share |
|---|---:|---:|---:|---:|
| Genre only | 60.42% | 6.04 | 260 | 33.79% |
| Musical hybrid | 64.58% | 6.46 | 309 | 28.06% |
| Unified without geography | 66.67% | 6.58 | 313 | 27.71% |
| Full unified | 83.33% | 8.25 | 389 | 39.67% |

The full unified model introduced an average of 3.42
new top-ten results relative to the musical hybrid.

Geography improved recommendation availability but
increased artist concentration.

Recommended albums averaged 4.125 available dimensions,
compared with 2.718 across the catalog. This suggests
a potential metadata availability bias, although its
causes were not isolated.

## Artist Diversity Evaluation

The same stratified sample was evaluated using optional
maximum recommendations per credited artist.

| Metric | Unlimited | Maximum two | Maximum one |
|---|---:|---:|---:|
| Query coverage | 83.33% | 83.33% | 83.33% |
| Mean results | 8.25 | 8.25 | 8.25 |
| Complete top-ten lists | 39 | 39 | 39 |
| Distinct albums | 389 | 394 | 391 |
| Mean unique credited artists | 10.70 | 12.55 | 14.68 |
| Dominant artist share | 39.67% | 19.42% | 10.17% |
| Ranking score retention | 100% | 99.79% | 99.20% |

Diversity constraints preserve individual mathematical
connection scores while changing candidate selection.

Recommended discovery configurations:

- Closest connections: unrestricted.
- Balanced discovery: maximum two albums per artist.
- Broad discovery: maximum one album per artist.

Balanced discovery is the proposed frontend default.
The API remains unrestricted by default.

## Preliminary Human Relevance Assessment

A single developer familiar with the musical domain
rated 12 selected recommendations on a five-point scale.

Rating scale:

1. Poor connection.
2. Weak connection.
3. Reasonable connection.
4. Strong connection.
5. Excellent connection.

| Reference | Recommended album | Artist | Rating |
|---|---|---|---:|
| Kind of Blue | Components | Bobby Hutcherson | 5 |
| Kind of Blue | Ballads | John Coltrane Quartet | 5 |
| Kind of Blue | Simply Stated | Terence Blanchard | 5 |
| Head Hunters | Decoy | Miles Davis | 5 |
| Head Hunters | Marching in the Street | Harvey Mason | 5 |
| Head Hunters | On the Corner | Miles Davis | 5 |
| Remain in Light | Only a Lad | Oingo Boingo | 5 |
| Remain in Light | Grassroots | 311 | 4 |
| Remain in Light | Controversy | Prince | 4 |
| Blue | Sundown | Gordon Lightfoot | 5 |
| Blue | Old Ideas | Leonard Cohen | 4 |
| Blue | songs | Adrianne Lenker | 4 |

### Results

- Connections evaluated: 12.
- Mean rating: 4.67/5.
- Median rating: 5/5.
- Excellent ratings: 8 (66.67%).
- Strong ratings: 4 (33.33%).
- Strong or excellent ratings: 100%.

These results provide preliminary qualitative support
for selected recommendations, including discoveries
introduced through broader artist diversity.

## Limitations

- The human assessment involved one developer-reviewer.
- Recommendations were selectively sampled and not blinded.
- No comparative human relevance evaluation was performed.
- The stratified sample is not population representative.
- Ranking score retention is a proxy for mathematical
  utility, not human satisfaction.
- Metadata completeness may affect recommendation exposure.
- Default weights have not been empirically optimized.
- Geography-only connections do not establish musical
  or cultural similarity.
- Historical associations are inherited from artists and
  do not establish album participation or causal influence.
- Historical coverage remains limited to approved contexts.
- Artist diversity uses exact identities and does not
  consolidate related ensembles.
- Local performance does not establish production scalability.
- The principal ablation and diversity experiments can
  be reproduced using scripts/evaluate_connections.py.
  Other diagnostic experiments remain interactive.

## Conclusion

The unified engine demonstrates scalable and explainable
multidimensional album discovery.

Additional connection dimensions expand discovery coverage,
while optional artist diversity substantially reduces
artist concentration with minimal loss of ranking score.

The preliminary human assessment supports the relevance
of selected recommendations but does not establish
statistically generalizable recommendation superiority.
