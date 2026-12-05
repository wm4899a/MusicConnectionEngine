# Overnight research run

This is a new, opt-in analytical workflow. It does not replace the active enrichment script or change application routes, models, schemas, permissions on the production catalog, or ingestion jobs. It requires a local PostgreSQL role with CREATEDB (or superuser), PostgreSQL client tools, Python dependencies already installed in the project environment, and NetworkX with Louvain support. It deliberately stops rather than falling back to the live database if isolated restoration fails.

## Runbook

From the repository root, activate the existing virtual environment. Install the four new files, review them, and run:

```sh
python -m pytest tests/ml/test_overnight_research.py -q
python -m scripts.overnight_research check
```

Commit only the four new files before launching. The controller records HEAD and extracts `git archive HEAD` into a private run directory. Uncommitted code is intentionally not used. Existing benchmark imports and schema contracts are required; the tests in this bundle are synthetic, not live PostgreSQL integration tests.

Start behind the exact enrichment log and process group (replace only when starting behind a different run):

```sh
umask 077
mkdir -p logs
nohup caffeinate -i "$VIRTUAL_ENV/bin/python" -u -m scripts.overnight_research run \
  --after-log logs/final_enrichment_20261204_171629.log --pgid 88453 \
  --wait-hours 8 --per-stratum 4 --samples 128 \
  > logs/overnight_research_$(date +%Y%m%d_%H%M%S).log 2>&1 < /dev/null &
```

Do not launch multiple controllers. Do not start additional importers or manually remove the shared enrichment lock. The controller waits for the named process group to exit, requires the exact final completion marker, and acquires the same shared lock used by enrichment. It runs serially and stops at the first failed required stage. The wait limit is eight hours, and individual stages have separate timeouts; this is not a promise that everything finishes within eight hours. `caffeinate` prevents idle sleep on AC power, not all forms of sleep; keep the Mac powered, lid open, and PostgreSQL running. Closing the terminal should not stop a properly detached nohup job. If a group is reused by an unrelated process, the controller may wait until timeout rather than proceed.

## Results and verification

```sh
python -m scripts.overnight_research status
```

The default private output is `~/mce_datasets/overnight_research/<run_id>/`. The controller preserves a compressed full database dump, SHA-256, archive listing, isolated PostgreSQL database `mce_research_<run_id>`, code archive, package versions, stage-specific logs, JSON artifacts, and a manifest. It revokes PUBLIC connect on the clone and sets its default transaction mode read-only after restoration. Child analysis processes also receive read-only connection settings and the clone database name. This is a protection against accidental writes, not a privilege sandbox for a database owner or superuser. The original database is not an analysis target. The database server and private backup must stay local, and no dump, source archive, lyric plan or research data should be pushed to GitHub. Backups may include authorized private lyric text and other restricted-source material; preserve access restrictions and never distribute them. Restoring a new database adds local disk usage; no automatic cleanup or database drop is performed.

| Artifact | Purpose |
| --- | --- |
| `manifest.json` | Stage outcomes, source revision, snapshot database, dump/source/report hashes |
| `catalog_audit.json` | Counts, article statuses and metadata coverage by stored release decade |
| `unified_enriched.json` | Existing ablation and evidence-penalty benchmark on the frozen catalog |
| `ranking.json` | Paired weight changes, random missingness trials, result retention, and eligible-candidate exposure comparisons |
| `network.json`, `network_*_membership.json` | Separate documented and co-credit graph statistics, communities, sampled bridges |
| `recordings.json`, `recording_audio_index.npz` | Numeric audio-only experimental index and sampled comparisons with BPM-only ranking |
| `lyric_profile_audit.json` | Structural counts by semantic model configuration and stored section token limits |
| `album_lyrical_plan.json` | Existing 500-album / 3,000-recording-request-budget planning CLI, not acquisition |
| `segmentation_probe.json` | Local cached multilingual model tested on synthetic long text, checking actual prefixed inference sizes |

The ranking experiment samples four references per available period/geography stratum, including unknown periods. It uses the same eligible candidates within each reference, excludes exact shared credited artists, and runs 26 configurations/trials per reference. Random masks are nested across missingness rates for a given reference/trial. The graph projection limits co-credit groups to 2–20 contributors and applies a fractional edge weight, with separate unweighted sampled betweenness. Recording scoring uses BPM plus four numeric audio features and requires at least three shared features including BPM. It is not beat matching or a DJ compatibility model. The lyric plan uses the established planning implementation and existing eligibility constraints; no new source request or rights approval occurs. No actual album-level semantic model is promoted by this run. The segmentation probe requires the existing locally cached model and may stop the run if that model is missing or fails; earlier completed artifacts remain available.

Interpretation: these are experiments in availability, stability, topology and metadata coverage, not proof of better listener recommendations, influence, cultural equivalence or historical causation. The older benchmark may sample different references if catalog metadata changed; do not report an uncontrolled before/after difference as an enrichment effect. Geographic comparisons use country associations, not recording locations. The cohort audit is not a historical graph evolution study. The source archive and local PostgreSQL dump together make a concrete reproducibility checkpoint; exact environment reconstruction still depends on the saved package inventory and local external assets. Local PostgreSQL server disk space is assumed to be on the Mac's checked volumes; if its data directory lives elsewhere, verify that filesystem separately.

If a stage fails, inspect its `.log` and manifest; preserve all completed artifacts and the isolated database. Do not retry the acquisition job or automatically drop any database. A fresh `run` creates a new run directory and new clone; it is not an automatic resume. Individual experimental workers can be rerun manually against the explicitly named protected clone using the frozen source and original virtual environment after inspecting the failure. No production database migrations are required.
