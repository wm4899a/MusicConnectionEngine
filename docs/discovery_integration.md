# Discovery integration

## User-facing structure

- Album pages retain live related-record recommendations and existing discovery controls. Journeys and musical neighborhoods live inside the same discovery section. Frozen-model comparisons are optional, not a second default list.
- Recording pages retain an independent audio-similarity interface. Audio scores do not establish harmonic compatibility or listening quality.
- Frozen results stay explicitly labeled. Existing snapshot identity checks, live recommendation routes, and research artifacts are unchanged. No automatic fallback to a different snapshot occurs.

## Configuration

Select a validated run explicitly. Configuration is resolved in order: Flask application configuration (`MCE_DISCOVERY_RUN_DIR`), the environment variable of the same name, then `~/.config/mce/discovery.json` containing `{"run_dir": "/absolute/path/to/run"}`. Without configuration the optional discovery API returns 503; ordinary catalog browsing remains available. The local file is outside the repository. Do not commit private research data or snapshots.

After changing the selected run, restart Flask. Keep its artifact files unchanged while serving. This uses the existing validated read-only snapshot store and does not refresh indexes or promote staging data.

## Verification

Run the discovery configuration/layout tests, existing precomputed-store and snapshot-exploration tests, then the full regression suite. Verify that album pages display one discovery section, live controls still work, the optional disclosure preserves the three frozen models, and recording pages load audio neighbors. Verify the unconfigured response with no override or local configuration (use isolated test configuration rather than deleting real settings).

## Remaining work

Frozen model comparisons still use their original ranking constraints. Related artist identities and diversity need separate model work. Community membership is not a historical genre classification. Staging promotion and an index rebuild are separate, gated operations.
