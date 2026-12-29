# BP Work Server

Coordination server for the Burnout Paradise decompilation workflow.

This service prevents multiple agents from claiming the same translation unit at
the same time. It stores live work status, owners, leases, goals, dependencies,
and an event log. It does **not** store reconstructed code, IDA exports, leaked
references, dossiers, or other decompilation evidence.

## Reconstruction dashboard

Artist Breaker on Xbox 360 is the default target at `/`. The headline, license and link
preview use matching code bytes across the catalogued executable. Only exact functions
and verified library code contribute. The matching history chart and ring share a scope switch.
Whole executable includes SDK matches and counts unnamed functions in the total.
Our code excludes both categories. The six phases and ten target profiles live in
`bp_work_server/project.py`. The build switcher next to
[matching history](http://127.0.0.1:8766/#match-history) follows the selected build.
Its chart supports both percentages and counts, with separate count axes for bytes
and functions. The original workflow reports supply the missing SDK
and unnamed byte totals for the first 1,811 Artist runs. Unavailable measurements
stay blank in the affected series.

The deprecated PC dashboard and work-server records live under `/#archive` and load
on demand. The matching page does not subscribe to work events. PC history ends on
[November 20, 2026](https://github.com/BurnoutDecomp/b5-decomp/commit/d21192332d58f729827be5652b256c6f96c08d95),
the last day the legacy port's code changed. The 30- and 90-day views count back
from the final archived measurement. The merged history retains all later snapshots.

For a local preview using public production data, run these commands from the repository
root after setting up the virtual environment.

```powershell
git submodule update --init
.\.venv\Scripts\python.exe preview.py
```

Open [the local preview](http://127.0.0.1:8766/). The preview serves local assets and
server-rendered HTML with read-only public data from decomp.adriwin.fr, cached for
55 seconds. It reads the public GitHub `x360` branch for activity. Selecting an archived
download takes you to the real download service and uses its normal quota. The preview
does not run imports or connect to a private database.

The normal work server still uses local SQLite. The workflow import continues to publish
Artist Breaker. To publish an additional target, put its schema-1 `bytematch.json` in
a separate directory, then run e.g. `bp-work-server --db data/bp-work.sqlite3 import-target
internal path/to/internal/progress`. This writes a separate `bp-work-match-internal.sqlite3`
beside the main database. Visit `/builds/internal` to see the result. Unpublished targets
show their roadmap objective without a percentage. The activity panel defaults to
`x360` and accepts `BP_MATCH_GITHUB_REF`. The archival ledger uses `BP_GITHUB_REF`.

## Current State

This repo contains an MVP server:

- FastAPI HTTP API.
- Live web dashboard at `/`.
- SQLite-backed store for local/dev deployment.
- Atomic TU claims.
- Lease expiry for abandoned work.
- Dependency-ranked `next` compatible with the existing `work next` behavior.
- Import from `BP-Decomp_Workflow/progress`.
- Append-only event log.
- Server-sent events for clients of the legacy work API.
- GitHub repo overview (info, recent commits, file tree) on the dashboard.
- Explorer panel to search/filter/sort every TU and function, with a detail
  drawer showing the data handed to agents (deps, dependents, funcs, goals).
- Git-derived contribution attribution per agent: "contributed to" (any
  surviving-line author) and "primary on" (dominant author), warmed
  incrementally against a local clone whose freshness the dashboard reports. `class:` TUs are
  attributed via `progress/class_homes.json`; the dashboard shows only
  GitHub-verifiable data (git-reconstructed events are hidden by default,
  `BP_HIDE_RECONSTRUCTED=0` to reveal).
- Unidentified-function accounting: `progress/unidentified.json` lists the functions
  IDA found in the shipped binary that carry no name. They join the **function**
  totals (the denominator is the binary, not the named part of it) under one
  synthetic `unidentified:` TU, and are excluded from every *translation unit*
  count, from `next`, and from claiming — an unnamed function is not a TU, and it
  is identified in IDA rather than under a lease.
- The evidence layer (2026-09-19): every other number on the dashboard is something a
  person declared. Three static audits from the workflow repo measure the tree against
  the console itself: `tools/re/funcaudit.py` (each reconstructed body vs the console's
  own function: missing bodies, switch case ids, event posts, named callees, asserts,
  uncited data) and `tools/re/stubaudit.py` (every body that is still a stand-in) run on
  every b5-decomp commit; `tools/re/asmaudit.py` (each function of the *built exe* vs the
  console's machine code: callees, branch counts, constants, tiers A/B/C/T, `[FLAG PC]`
  markers counted) runs on every published build. The import loads
  `progress/funcaudit.json`, `stubs.json` and `asmaudit.json` (idempotent per commit /
  per build) into `audit_run`, `audit_finding` / `audit_file`, `stub` / `stub_file`,
  `asm_function` / `asm_file`. The dashboard's **Console gaps** panel lists them without
  a score: the files whose functions lack something the console's code has (switch case
  ids, event posts, callees, asserts, a body; context-only findings such as log strings
  are left out) and the stubs, each beside its largest items, with per-file drawers that
  list every function. (Until 2026-11-19 a Verified vs Console panel drew these audits as
  an "audit clean" ring with a history and an instruction-shape bar; that read as a second
  progress score, which a static audit is not, and byte matching now measures the code
  against ARTIST directly.) The per-TU drawer carries its "Console audit", instruction
  shape included; one Live Event per commit or build that moved the numbers is blamed on
  the b5-decomp author.
- The byte-match layer (2026-11-19): b5-decomp's `x360` branch is compiled with the Xbox 360
  XDK and compared with ARTIST function by function (the workflow repo's `tools/bytematch/`,
  `work match`). Contributors commit per-object records under `progress/bytematch/`; the
  workflow repo's `bytematch.yml` joins them with the branch head after every push to `x360`
  or to the records and publishes `progress/bytematch.json`. The import loads it (skipped when
  its content is unchanged) into `bytematch_func` / `bytematch_file` / `bytematch_area` /
  `bytematch_meta`, appends one `bytematch_run` per distinct summary (the history), and logs a
  `bytematch` event. The dashboard's **Byte matching** panel draws the state ring, the facts,
  the history, the recently matched functions, the X360 treemap (the progress map's renderer
  in two X360 modes, units and functions), per-area bars and a filterable function list.
- Downloads: every build keeps the exe-only bundle CI uploaded beside the merged zip; the
  Download button is a chooser (full game, or the exe/DLL update for anyone who already
  has the assets, with a note on whether the assets changed). Downloads count unique
  addresses per day; each address has a daily quota per kind (`BP_DL_FULL_PER_DAY`,
  `BP_DL_UPDATE_PER_DAY`), and with `BP_DOWNLOADS_ACCEL` set nginx streams the file
  from an internal location so the multi-GB body never passes through Python.
- File-tree entries and TU destinations link straight to the file on GitHub.
- Burnout Paradise themed dashboard built on the shared b5-decomp-webui library, the
  same look and components as Paradise Online (see *Look and shared UI* below).
- Small stdlib HTTP client for `work.py` integration.

PostgreSQL is the right production database once more people are using it, but
the public protocol should not need to change.

## Quick Start

From the repo root, `launch.ps1` sets up a local `.venv`, refreshes the database
from the workflow checkout, and serves. It resolves every path relative to
itself, so the repo can live anywhere.

```powershell
.\launch.ps1                                  # serve on 127.0.0.1:8765
.\launch.ps1 -HostName 0.0.0.0 -Port 8765     # bind for LAN access
.\launch.ps1 -NoImport                         # serve existing db, skip import
```

By default the workflow checkout is expected as a sibling folder
(`..\BP-Decomp_Workflow`). Override with `-WorkflowRoot <path>` or the
`BP_WORKFLOW_ROOT` environment variable; override the database with `-Db` or
`BP_WORK_DB`.

## Manual Setup

The dashboard's UI library is a git submodule: clone with `--recurse-submodules`, or
run `git submodule update --init` in an existing clone (`launch.ps1` does this when it
is missing). `git config submodule.recurse true` keeps it in step on every pull.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e .[dev]
```

## Import Workflow Progress

```powershell
bp-work-server --db data\bp-work.sqlite3 import ..\BP-Decomp_Workflow --reset
```

Expected scale for the current workflow snapshot:

```text
4319 TUs
27549 funcs
21548 dependency edges
3 goals
```

## Run

```powershell
bp-work-server --db data\bp-work.sqlite3 serve --host 0.0.0.0 --port 8765
```

Health check:

```powershell
Invoke-RestMethod http://localhost:8765/health
```

Dashboard:

```text
http://localhost:8765/
```

Ask for the next ranked work item:

```powershell
Invoke-RestMethod "http://localhost:8765/next?n=5"
```

Claim work:

```powershell
Invoke-RestMethod http://localhost:8765/claims `
  -Method Post `
  -ContentType "application/json" `
  -Body '{"tu":"GameSource/Foo/Bar.cpp","agent":"adrian-codex-1","lease_seconds":7200}'
```

## GitHub Dashboard Panel

The dashboard mirrors a GitHub repository (default `BurnoutDecomp/b5-decomp` on the
`dev` branch): description, stars/forks/issues, recent commits, and the file
tree. The browser only talks to this server's `/github/overview` endpoint; the
server proxies and caches GitHub so every viewer shares one upstream request.

Rate limits are handled in two layers: a per-resource TTL plus conditional
`ETag` requests (GitHub does **not** count `304 Not Modified` responses against
the limit). Unauthenticated access allows 60 requests/hour; set a token to raise
it to 5000/hour.

```powershell
$env:GITHUB_TOKEN = "ghp_xxx"          # optional, raises the rate limit
$env:BP_GITHUB_OWNER = "BurnoutDecomp" # optional overrides
$env:BP_GITHUB_REPO  = "b5-decomp"
$env:BP_GITHUB_REF   = "dev"
```

## Explorer API

The dashboard's Explorer is backed by read-only JSON endpoints:

```text
GET /api/facets           # filter options: sources, statuses, goals
GET /api/tus              # search/filter/sort TUs (q, status, source, goal, owner, sort, order, limit, offset)
GET /api/tu?id=<tu>       # full detail for one TU (funcs, deps, dependents, goals)
GET /api/funcs            # search functions (q, status, tu, limit, offset)
```

`sort` accepts `id`, `funcs`, `updated`, `status`, or `queue` (dependency-ranked,
matching `next`).

## Syncing the Server

When commits reach `b5-decomp` (or the workflow's `progress/` files) outside the
server's normal claim/submit flow, refresh the server's derived state: re-resolve
class homes, re-import the progress files, then re-warm Git attribution.

**The easy way — one command.**

- **Local server** (this repo's dev DB) — from the server repo:

  ```powershell
  .\sync.ps1                 # backup -> resolve class homes -> import (no reset) -> warm
  .\sync.ps1 -Reconcile      # also reconcile status.json from committed files (promote-only)
  ```

- **Remote server** (over HTTP) — from the workflow repo:

  ```powershell
  work server-update                 # refresh class homes, push, re-import on the server
  work server-update --reconcile     # also reconcile status.json (promote-only)
  ```

Both preserve live claims + the event log (no `--reset`), and `sync.ps1` backs up the
DB first (timestamped, never clobbered). The remote path re-warms attribution lazily on
the next dashboard view. Every import also records one `snapshot` of the rings' totals
for the dashboard's Evolution panel; a fresh database gets its past with
`bp-work-server history-backfill <full workflow clone> --out snaps.json` (run where the
clone has history; the server's own clone is shallow) then `history-import snaps.json`
(see `docs/protocol.md`).

**The manual steps** (what those commands wrap):

```powershell
# 1) Workflow repo: refresh the derived inputs from the new commits
cd ..\BP-Decomp_Workflow
git pull                                          # new commits + reconciled status.json
git -C b5-decomp fetch origin dev                 # local clone needs them for git-blame
python tools\work\resolve_class_homes.py --apply  # refresh class TU -> real home-file map

# If the new commits also changed which TUs are done and status.json is not
# already reconciled, regenerate it from the committed files first:
python tools\work\reconcile_from_files.py --apply --no-demote

# 2) Server repo: re-import progress, then re-warm attribution
cd ..\BP-work-server
bp-work-server --db data\bp-work.sqlite3 import ..\BP-Decomp_Workflow
bp-work-server --db data\bp-work.sqlite3 warm-attribution-cache `
    --decomp-root ..\BP-Decomp_Workflow\b5-decomp --branch dev
```

- `import` (without `--reset`) updates TU status/metadata and reads
  `progress/class_homes.json`, preserving existing data.
- `warm-attribution-cache` recomputes Git surviving-line attribution for the new
  revision. The dashboard also auto-warms when it sees a new repo revision, so the
  explicit warm is optional. It is **incremental**: `git blame` for a file depends
  only on that file's own history, so when the previously warmed revision is an
  ancestor of the new one, every destination whose file is untouched between them
  is carried forward verbatim and only the files a push actually changed are
  re-blamed. A full pass over the whole tree takes about an hour; a typical push
  takes seconds. Pass `--full` to force a complete re-blame (rarely needed — a
  force-push is detected and falls back on its own).
- `resolve_class_homes.py` maps each `class:` TU to the committed file that holds
  its code, so class work attributes to its authors instead of a synthetic
  `src/classes/<Class>.cpp` path; ambiguous classes are left unmapped, never guessed.

> There is intentionally **no event-reconstruction command**. Synthesizing
> `review_pass` events from git history (a removed `reconcile-events` tool) produced
> fabricated events stamped with commit dates; per-person credit is now derived
> purely from Git attribution. Any reconstructed events left from that era are
> hidden by default (`BP_HIDE_RECONSTRUCTED=0` to reveal them).

## Look and shared UI

The dashboard shares its look with Paradise Online (`b5-decomp-server`): both pages
are built from the [b5-decomp-webui](https://github.com/Adriwin06/b5-decomp-webui)
library. `bp_work_server/static/b5-ui/` is a git submodule on that library's `dist`
branch, which holds only its built files; `webui.json` there names the version and
commit. The library owns the styles, game artwork, branding and presentation
components. This application supplies data, server rendering, routing, page
composition and application state.

The page explicitly enables the library's reconstruction dashboard preset.
Its stylesheet is scoped to `html.b5-ui.b5-dashboard`. The library also supplies
`dashboard-fragments.json`, which the server uses for the license, status symbols
and circuit, plus the interactive controls, timeline and map scripts. Work on
these in `b5-decomp-webui/src/dashboard/` and preview the library's
`gallery/dashboard.html`. Keep the library checkout under `static/b5-ui` a clean
distribution. Paradise Online has its own pin and uses only the core.

To take a new library release, then commit the new submodule pointer:

```powershell
git submodule update --remote bp_work_server/static/b5-ui
```

The deploy workflow checks the submodule out after each pull, and the server asks
browsers to revalidate those files. Use the library's classes for new shared controls
and extend the library for new presentation needs. See its component reference.

## Production

The live server runs this app in Docker under systemd: `Dockerfile` and `compose.yaml` build
and run it, and every push to `main` redeploys it through `.github/workflows/deploy.yml`.
[deploy/docker/README.md](deploy/docker/README.md) covers the layout, deploys and first-time
setup. `requirements.lock` pins the dependency versions the image installs.

## Tests

```powershell
python -m pytest -q
python -m compileall bp_work_server
```

## Protocol

See [docs/protocol.md](docs/protocol.md).

The `BP-Decomp_Workflow` integration is opt-in:

```powershell
$env:WORK_SERVER = "http://your-server:8765"
$env:WORK_AGENT = "adrian-codex-1"
work next
work start "GameSource/Foo/Bar.cpp"
```

When `WORK_SERVER` is unset, the original local-only `work` behavior is unchanged.
