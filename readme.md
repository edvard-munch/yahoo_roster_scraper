League has to be publicly viewable to scrape data.

## UV workflow

Dependency updates are proposed weekly by Dependabot for Python packages (including
transitive and development dependencies) and GitHub Actions. Updates require review;
they are not merged automatically.

The **Dependency security** workflow audits all locked Python dependency groups on
pull requests, pushes to `master`, and weekly. It also supports manual runs. It fails
on known vulnerabilities, including those without a fix, or if the audit cannot
complete. It does not use Google credentials or run the scraper.

To make a failed audit block merging, require **Audit locked Python dependencies**
in the repository's branch protection or ruleset settings after its first run.
Scheduled runs use the default branch and GitHub's Actions notification settings.

Run the same audit locally (the generated file is temporary and is not committed):

```bash
uv export --locked --all-groups --no-emit-project --output-file /tmp/roster-audit-requirements.txt
uv run --locked --only-group audit pip-audit --requirement /tmp/roster-audit-requirements.txt --require-hashes --disable-pip --strict --progress-spinner off
```

The `audit` group keeps the auditor version in `uv.lock` and allows Dependabot to
propose updates to the auditor itself.

Install dependencies from lockfile:

```bash
uv sync
```

Run tests:

```bash
uv run --group dev pytest
```

Run lint checks:

```bash
make lint
```

Format code:

```bash
make fmt
```

Install pre-commit hooks (runs format, lint, and tests before each commit):

```bash
uv run --group dev pre-commit install
```

Run scraper:

```bash
uv run yahoo-roster-scraper
```

## Google spreadsheet lifecycle helpers

The per-league stats spreadsheet helpers require both the Google Sheets API and
Google Drive API enabled in the OAuth project's Google Cloud console. They reuse
`google_credentials.json` and `google_token.pickle`; an older token without the
`drive.file` scope will trigger browser consent once. Do not commit either file.

`league_spreadsheets.resolve_league_spreadsheet` accepts injected Sheets and Drive
clients and a `LeagueConfig`. It creates a spreadsheet named after the Yahoo league, with an empty `MATCHUPS`
tab plus a hidden `_config` tab, then reuses the tagged spreadsheet on later runs.
Drive discovery uses private app metadata, not a local registry or the file title.
Use the same Google account and OAuth client across machines for discovery.
Ambiguous matches and missing/mismatched configuration are errors, not reasons
for creating a replacement spreadsheet. Select full stats → Google Sheets in the
interactive CLI to create or reuse one.

## Cloud Google Sheets authentication

`google_api_auth.cloud_sheet_service()` is the non-interactive authentication
factory for future cloud entrypoints. It uses Application Default Credentials
(ADC) with the Sheets scope only. The CLI continues using its existing browser
OAuth flow; it does not automatically switch to cloud authentication.

For Cloud Run:

1. Enable the Google Sheets API in the Google Cloud project.
2. Create a dedicated service account and assign it as the Cloud Run service's
   runtime identity.
3. Share each target spreadsheet with that service account's email as **Editor**.
   IAM roles alone do not grant access to a privately owned spreadsheet.
4. Let ADC use the attached identity. Do not upload `google_credentials.json`,
   `google_token.pickle`, or a downloaded service-account key into the container.

This client updates an existing spreadsheet by ID; it does not request Drive
permission or discover/create files. Missing ADC or authentication/client errors
propagate to the caller, without falling back to browser authorization.

For a local test using your own Google account rather than a service account:

```bash
gcloud auth application-default login \
  --client-id-file=google_credentials.json \
  --scopes=https://www.googleapis.com/auth/spreadsheets
```

Local ADC is separate from the scraper's OAuth token. A successful local-user ADC
test does not verify the deployed service account's spreadsheet access.

## Authenticated HTTP scraper endpoint

The synchronous FastAPI service provides:

- `GET /health`: public liveness check, with no scraping or Google authorization.
- `POST /scrape`: accepts only `{"spreadsheet_id": "<spreadsheet ID>"}` and reads
  league/season/date settings from that spreadsheet's `_config` tab.

After installing dependencies (`uv sync --group dev`), start it locally:

```bash
export SCRAPER_API_SECRET="$(openssl rand -hex 32)"
uv run uvicorn roster_scraper.web:app --host 127.0.0.1 --port 8080
```

Keep the secret in your environment (Secret Manager when deployed), not in source
code or the spreadsheet. Clients must send `Authorization: Bearer <secret>`.
Anyone holding this secret can request runs against spreadsheets accessible to the
backend identity, so restrict who can read it and rotate it if exposed.

For example, from another terminal with the same secret configured:

```bash
curl http://127.0.0.1:8080/health
curl -X POST http://127.0.0.1:8080/scrape \
  -H "Authorization: Bearer $SCRAPER_API_SECRET" \
  -H 'Content-Type: application/json' \
  -d '{"spreadsheet_id":"YOUR_SPREADSHEET_ID"}'
```

**A successful POST performs a real refresh:** it clears/rewrites stats values and
synchronizes team tabs. The response arrives after the run finishes. This endpoint
uses `cloud_sheet_service()` (ADC); it never launches installed-app OAuth. Share
that spreadsheet with the runtime service account as Editor, or configure local
ADC as described above for testing. No Drive lookup or spreadsheet creation is
performed by this endpoint.

Responses: `200` complete, `401` missing/invalid bearer token, `422` malformed
request or invalid `_config`, `502` league/upstream API failure, `503` missing
server secret or unavailable Google credentials, `500` unexpected scraper failure.
Upstream error bodies and bearer tokens are not returned or logged by the HTTP
handler. Run details remain in `_config` and existing scraper logs.

The HTTP layer creates Google clients per request. Its default runtime uses the
neutral Yahoo scraper service and does not import the CLI. Keep the
existing `uv run yahoo-roster-scraper` command for interactive local runs.
Apps Script integration and distributed run locking are separate steps. Avoid overlapping runs against the same spreadsheet in this
synchronous version; use a single worker/concurrency of one when deploying it.

## Cloud Run packaging

The HTTP service can be built with `docker build -t yahoo-roster-scraper:cloud-run .`.
The container runs as a non-root user and requires `SCRAPER_API_SECRET` at startup;
its launcher uses Cloud Run's `PORT` and one Uvicorn worker. Local CLI usage is
unchanged. See [deployment instructions](deployment/README.md) for Secret Manager,
service-account spreadsheet access, the Cloud Run template, and smoke tests.

## Run from a Google Sheet

Full stats output supports **Current** and **Next** matchup weeks in both the
interactive CLI and the Google Sheets sidebar. The CLI asks for the matchup week
after selecting full stats output; Enter keeps Current. Next discovers Yahoo's
next pairings and actual dates (including extended matchup periods), rather than
assuming a Monday–Sunday week. Leave the start-date override blank for the whole
future matchup; an override must be within that matchup's dates.

Next projects supported skater categories using current rosters and player averages,
starting from zero. It never adds current-week scores. Unsupported categories such
as goalie ratios remain blank. The MATCHUPS header shows the selected Yahoo week,
date range, and effective start. If Yahoo has not published complete future data,
the run fails instead of substituting current matchups or writing partial stats.
Simple roster/position exports continue to use their existing behavior.

For non-interactive runs, set `_config.matchup_week` to `next`; missing or blank
means `current`. It requires an in-progress season. Successful runs replace the
spreadsheet's stats tabs, so use a copy if you want separate current/next reports.
Update the Apps Script files and the deployed Python code together; see the
[sidebar setup guide](google_apps_script/README.md#use-the-sidebar).

Install the container-bound menu/sidebar using
[the Apps Script instructions](google_apps_script/README.md). It edits the bound
spreadsheet's `_config` and calls Cloud Run or dispatches GitHub Actions using
credentials from Script Properties. The interactive Python CLI remains available and unchanged.

## Non-interactive job / GitHub Actions command

The job command refreshes an **existing** spreadsheet using ADC and its `_config`
settings. It does not use the Cloud Run URL or bearer secret, create spreadsheets,
start browser OAuth, or ask questions. The interactive CLI and Cloud Run endpoint
remain unchanged.

After `uv sync`, run:

```bash
uv run yahoo-roster-scraper-actions --spreadsheet-id YOUR_SPREADSHEET_ID
# Equivalent module entrypoint:
uv run python -m roster_scraper.actions --spreadsheet-id YOUR_SPREADSHEET_ID
```

Use only the spreadsheet ID, not its full URL. Configure ADC before execution:
locally as described above, or in GitHub Actions through Google Workload Identity
Federation (preferred) or a service-account credential supplied securely by the
workflow. Share the target spreadsheet with that Google identity as **Editor**.
No credentials belong in workflow inputs, command arguments, source code or
uploaded artifacts. The Google Sheets API must be enabled.

Exit codes: `0` successful completion, `1` authentication/config/scraping failure,
`2` invalid/missing command arguments. The existing sheet runner records lifecycle
status and errors in `_config`; a failed command must not be retried automatically
without checking whether a prior run is still active. The command emits concise
failure messages rather than raw Google errors or credential-bearing tracebacks.

**Running this command updates real stats and synchronizes team tabs.** `--help`
is safe without credentials and does not call Google/Yahoo. The Actions workflow,
per-spreadsheet concurrency policy, and Apps Script GitHub dispatch are described
in the linked hosting guides below.

## GitHub Actions hosting option

[GitHub Actions setup](deployment/GITHUB_ACTIONS.md) describes the manually/API-
triggered spreadsheet refresh workflow, Google keyless identity federation,
environment variables, permissions, and per-spreadsheet concurrency handling.
It uses the non-interactive Actions command; Cloud Run remains an independent
option. The bound Apps Script sidebar can select either provider using `BACKEND_TYPE`;
see [its setup guide](google_apps_script/README.md) for GitHub token configuration.

## Spreadsheet run timestamp timezone

Set `_config.timezone` to an IANA name, for example `Europe/Moscow` or
`America/New_York`. `run_started_at` and `last_run` are written as local ISO
timestamps with an explicit UTC offset, e.g. `2026-10-13T14:33:49+03:00`.
The runner starts from an aware UTC instant and converts it to that timezone,
independently of the PC, GitHub runner or Cloud Run server timezone.

Missing/blank settings default to `UTC`; invalid names fail before scraping.
When saving/running through the updated bound Apps Script, a missing/blank
`timezone` is seeded from **File → Settings → Time zone**. An existing custom
value is preserved, including on CLI updates. To change it later, edit the
`timezone` row in the hidden `_config` tab; changing the spreadsheet setting does
not overwrite an existing value automatically. The sidebar displays the saved
zone alongside the raw offset-aware timestamps; if unset, it previews the
spreadsheet timezone marked “not saved” until Save settings or Run is clicked.

This preference affects run timestamps **only**, not NHL schedule windows or the
schedule start-date override. Existing offset-less timestamps remain untouched;
new runs use the new format. `tzdata` supplies timezone rules in containers where
an operating-system timezone database may not be available. Copy the updated
`Code.gs`/`Sidebar.html` into existing bound projects to get automatic seeding.
