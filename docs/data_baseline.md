# Verified Data Baseline

Date: December 2, 2026

## Catalog inventory

| Entity | Count |
|---|---:|
| Artists | 18,699 |
| Albums | 71,237 |
| Album releases | 67,711 |
| Artist-album associations | 87,319 |
| Recordings | 785,550 |
| Release-recording associations | 799,472 |
| Music credits | 1,226,958 |
| Credit-instrument associations | 127,102 |
| Genres | 2,227 |
| Genre relationships | 3,785 |
| Album-genre associations | 123,207 |
| Bulk genre evidence records | 123,044 |
| Instruments | 1,063 |
| Record labels | 12,930 |
| Musical works | 190,314 |
| Artist-work relationships | 142,133 |
| Recording-work relationships | 263,027 |
| Musical lineage relationships | 121,951 |
| Historical entities | 24,653 |
| Historical statements | 109,068 |
| Historical entity relationships | 91,924 |
| Historical temporal facts | 28,057 |
| MusicBrainz geographical areas | 120,169 |
| Recording audio feature records | 280,524 |
| WASABI song identities | 110,342 |
| WASABI annotations | 200,335 |
| WASABI topic definitions | 60 |

## Metadata coverage

### Artists

Denominator: 18,699 artists.

| Field | Populated |
|---|---:|
| MusicBrainz identities | 18,699 |
| Wikidata identities | 12,597 |
| Country values | 16,786 |
| Descriptions | 10,662 |

There are 193 distinct nonempty stored artist country values.

### Albums

Denominator: 71,237 albums.

| Field | Populated |
|---|---:|
| Primary type | 71,237 |
| Release date | 69,255 |
| Release editions | 67,711 |
| Genre assignments | 41,895 |
| Record labels | 58,821 |
| Audio profiles | 32,198 |
| Completed catalog article extracts | 15,419 |

### Recordings

Denominator: 785,550 recordings.

| Field | Populated |
|---|---:|
| Positive known durations | 730,366 |
| Personnel credits | 767,227 |
| Audio features | 280,524 |
| Musical work relationships | 258,048 |
| WASABI annotations | 87,634 |

### Genres

Denominator: 2,227 genres.

| Field | Populated |
|---|---:|
| External identities | 2,207 |
| Descriptions | 1,360 |
| Assigned to albums | 1,142 |

## Integrity verification

- 103 structural checks passed.
- All 62 foreign key checks passed.
- No duplicate external identities in the inspected columns.
- No unvalidated PostgreSQL constraints.
- No orphaned inspected polymorphic references.
- No mismatches in inspected catalog reference identities.
- All 67,711 release track counts matched stored track lists.
- All 121,951 musical lineage relationships contained the
  expected provenance keys.
- Nine valid zero-position tracks were preserved.
- Existing importer idempotency tests were identified for
  several ingestion components.

These checks verify structural consistency and required
evidence presence, not universal factual accuracy.

## Local database performance

Timings include SQL execution and retrieval of query results.

| Query | Median (ms) | Maximum (ms) |
|---|---:|---:|
| Artist search | 3.15 | 4.18 |
| Album search | 12.67 | 14.54 |
| Artist profile | 0.10 | 2.68 |
| Artist discography | 0.33 | 0.66 |
| Artist credits | 0.14 | 1.20 |
| Artist historical associations | 0.35 | 0.97 |
| Album profile | 0.10 | 0.17 |
| Album genres | 0.12 | 0.33 |
| Album release editions | 0.10 | 0.15 |
| Album audio profile | 0.42 | 1.24 |
| Release track listing | 0.58 | 0.97 |
| Release personnel | 0.19 | 1.16 |
| Release instrumentation | 0.22 | 2.44 |
| Genre relationships | 0.13 | 0.52 |
| Recording audio features | 0.09 | 0.15 |
| Recording lyrical annotations | 0.31 | 0.83 |
| Musical lineage lookup | 0.13 | 0.26 |

All 17 sampled query categories met the proposed local
prototype latency targets with zero timeouts.

The measurements do not represent concurrent workload
testing, worst-case global workloads, full API latency
or recommendation computation time.

## Infrastructure verification

| Metric | Result |
|---|---|
| Database size | 3,202 MB |
| Base tables | 54 |
| Views | 1 |
| Indexes | 149 |
| Constraints | 538 |
| Index storage | 653 MB |
| Numbered migrations | 22 |
| Fresh schema comparison | Exact inspected inventory match |
| Backup restoration | Passed |
| Backup checksum | Verified |
| Automated tests | 1,896 passed |
| Test execution time | 3.14 seconds |

## Deferred data acquisition

The catalog is frozen for the presentation baseline.

Remaining enrichment opportunities include incomplete genre
coverage, additional release editions, article enrichment,
audio analysis, lyrical annotations and broader historical
coverage.

Approximately 10,257 albums have no catalog depth enrichment
status record. An additional 41,628 have a recorded no-match
status.

The 20 genres without external identities remain unresolved
rather than being assigned unsupported mappings.

Further enrichment should be guided by its contribution to
discovery quality, not by coverage percentages alone.
