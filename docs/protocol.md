# BP Work Server Protocol

The server coordinates claims and status for Burnout Paradise decompilation work.
It does not store IDA exports, leaked references, dossiers, or reconstructed code.
Those stay in `BP-Decomp_Workflow` and Git.

## Core Rules

- The server is authoritative for live TU status.
- `POST /claims` is the only way to claim work.
- Claims are leases. Agents must heartbeat or the server returns stale work to `todo`.
- Git remains authoritative for code review and source changes.
- A TU should become `done` only after the local compile/review policy has passed.

## Authentication (worker ids)

Access is gated by a **server-issued worker id (token)**, so the server URL does not need
to be secret — knowing the URL is not enough, you need a valid id. The maintainer mints
ids and hands them out privately.

- Each id maps to a **username**. Clients send the id in the `X-Work-Token` header; the
  server resolves it to the username and records the **username** as the claim owner. The
  id itself is never stored on TU rows or in the event log.
- Enforcement is **on by default** (`BP_WORK_REQUIRE_TOKEN=1`). Every write endpoint
  (`/claims`, `/claims/next`, heartbeat, release, `/tu/*`) requires a valid id; a
  missing/invalid/revoked id returns `401`. Read endpoints and the dashboard stay open.
  Set `BP_WORK_REQUIRE_TOKEN=0` (or `false`/`no`/`off`) to disable it for a fully
  private/trusted deployment, in which case the request body `agent` is used.
- **Admin is a role on a worker id** (`is_admin`), not a separate shared secret — there is
  no `BP_WORK_ADMIN_TOKEN`. The `/admin/*` endpoints (mint/list/revoke ids, import, sync,
  reset, event reconciliation) require an id whose worker has the admin role: a non-admin
  id gets `403`, a
  missing/invalid id `401`. Bootstrap the first admin on the host with the direct-DB CLI
  `bp-work-server worker add <name> --admin` (needs no existing admin).
- Revoking an id immediately blocks it; existing claims are unaffected until their lease
  expires or they are reassigned. Worker ids survive `/admin/sync?reset=true`.

## Statuses

| Status | Meaning |
| --- | --- |
| `todo` | Available to claim. |
| `in_progress` | Claimed by an agent with an active lease. |
| `compiled` | Local compile gate passed; waiting for review or merge policy. |
| `done` | Accepted complete work. |
| `blocked` | Not claimable until manually unblocked. |
| `external` | Supplied by existing vendor source or a host platform implementation. Separate from reconstructed `done`; not claimable, even with force. |

External TUs satisfy dependency availability. Their unrecorded functions become
`external`; actual recovered/compiled/reviewed functions retain their statuses.
`totals.external_tus` and `totals.external_funcs` report these separately from
`done_tus` and `done_funcs`. They remain in the denominators. Headline TU
completion combines `done_tus` and `external_tus`; function coverage combines
`done_funcs` and `external_funcs`. The legends, maps, filters, goal counts and
history keep reconstruction and external implementations separate. Legacy
`tu_percent` and `func_percent` still measure reconstruction alone. Headline
percentages are calculated from the raw counts and rounded once for display.
The classification identifies the provider; it does not certify parity of
every console SDK API.

`POST /tu/{tu_id}/external` accepts the same `{agent, reason}` shape as blocking.
The reason must explain the provider/source. Active or compiled work is protected.
`POST /tu/{tu_id}/unblock` explicitly returns the TU to reconstruction. External
decisions survive durable exports, metadata imports and per-commit source audits.

### Build availability

The **Available in Build** view separates linked source (blue), a confirmed
external provider (purple), and no inclusion evidence (grey). An `external` TU
status alone is insufficient. `external_build_provider` contains the provider
name, kind and evidence from active link inputs or mounted/staged PC backends.
Mappings are explicit; existing source files, dependency checks and comments do
not establish linkage. Unverified capture, effect and crypto implementations
remain grey. Provider availability does not certify console SDK feature parity.

Every workflow import refreshes provider evidence from the current build script.
Removing its library/backend/staged runtime revokes the evidence; an unavailable
checkout preserves the last imported snapshot. Neither reconstruction statuses
nor the original `linked` flag are changed to represent an external provider.

Dashboard/map totals expose `source_linked_tus`, `external_build_tus`,
`available_tus` and `available_percent` (dashboard). `available_tus` is the union:
a TU supplied externally and also marked linked contributes once, in purple.
Legacy `linked_tus`/`linked_percent` retain their source-inclusion meaning.
History adds `tu_source_linked`, `tu_external_build` and `tu_available`; earlier
points are left unknown rather than inventing historical provider coverage.

## Endpoints

### `GET /health`

Returns server liveness and version.

### `GET /`

Serves the live read-only dashboard for humans. It shows progress counts, active
agents, active work, the next queue, imported goals, blocked TUs, and recent
events.

### `GET /api/progress-map?include_functions=false`

Returns the unpaginated progress-map snapshot (`units`, `totals`,
`include_functions`, `server_time`). Each unit includes its original `id`,
`source`, `dest_path`, TU `status`, `linked` flag, goal memberships,
`function_count`, `recorded_funcs`, and an `unidentified` flag.
`function_count` counts actual function rows rather than the declared TU metadata.

With `include_functions=true`, each unit also carries `functions`, containing
individual `name` and `status` values. Function statuses are independent of TU
statuses: a blocked unit can contain reviewed functions, and a unit marked done
does not make its todo functions recorded. Recorded coverage counts non-todo
function rows, matching `/dashboard/state`.

The unidentified container is an implementation bucket for functions, not a
translation unit. It contributes to function totals and individual function
tiles, but is excluded from TU/linkage maps and `/api/tus` results.
Snapshots are cached and gzip-compressed; no attribution work runs on this path.

The dashboard defaults to a function-weighted TU treemap. Functions mode gives
every individual function equal weight, using its own status; In Executable uses
TU linkage. Map/List and metric selections are remembered locally. Original
headline percentages keep their existing count-based meaning.

### `POST /admin/import?workflow_root=...&reset=false`

Imports `progress/tu_index.json`, `progress/status.json`, `progress/tu_deps.json`,
and `progress/goals.json` from the workflow repo.

Use `reset=true` for the initial import or for rebuilding a disposable dev server.
Avoid `reset=true` on a live server unless you intentionally want to discard claims.

All `/admin/*` endpoints require an `X-Work-Token` whose worker has the admin role.

### `POST /admin/workers`  (admin)

Mints a new worker id bound to a username. `is_admin` grants the new id the admin role.
Returns the id once — give it to the user privately; they set it as `WORK_AGENT`.

```json
// request
{ "username": "Adrian", "is_admin": false }
// response (201)
{ "token": "AbC123…urlsafe", "username": "Adrian", "is_admin": false }
```

### `GET /admin/workers`  (admin)

Lists workers (`token`, `username`, `active`, `is_admin`, `created_at`, `last_seen`).

### `DELETE /admin/workers/{token}`  (admin)

Revokes a worker id (`204`; `404` if unknown). Revoked ids can no longer authenticate.

### `POST /admin/bytematch/measure`  (admin)

Body `{"sha": "<full x360 commit>"}`. Queues a byte-match measurement of that native commit
for the root runner (`deploy/bytematch/README.md`) and answers its status: `202` when newly
queued, `200` for one already queued, running or finished. A failed measurement, or one whose
runner stopped, is queued again. Used by BP-Decomp_Workflow's `bytematch.yml`
(`tools/bytematch/remote.py`).

### `GET /admin/bytematch/measure/{sha}`  (admin)

The status: `state` (`queued`, `running`, `done`, `failed`, `superseded` when the commit stopped
being the tip of `x360` before it was measured), `progress`, `error`, and `result` (counts)
once done. `404` for a commit never requested.

### `GET /admin/bytematch/measure/{sha}/bundle`  (admin)

The finished measurement as gzip-compressed JSON: the records whose result changed, the
sources whose records go away, and `state.json`. `404` until the state is `done`.

### `GET /next?n=5&goal=boot-trace`

Returns dependency-ranked `todo` TUs. If `goal` is omitted, the imported active goal
is used. Goal ranking counts unresolved dependencies inside the goal only, matching
the existing `work next` behavior.

### `POST /claims`

Atomically claims a TU.

Request:

```json
{
  "tu": "GameSource/Foo/Bar.cpp",
  "agent": "adrian-codex-1",
  "lease_seconds": 7200,
  "force": false
}
```

Responses:

- `201`: claim succeeded.
- `409`: TU is already claimed, compiled, done, or blocked.
- `404`: unknown TU.

### `POST /claims/next`

Atomically ranks the `todo` queue and claims the top `n` TUs for one agent in a
single transaction. This is the "checkout" path: concurrent agents calling it get
**distinct** work, with no rank-then-claim race window. Leases auto-expire, so
over-claiming self-heals (claim 5, finish 1, the rest return to `todo`).

Request:

```json
{
  "agent": "adrian-codex-1",
  "n": 5,
  "lease_seconds": 7200,
  "goal": "boot-trace"
}
```

`goal` is optional; when omitted the imported active goal is used (same ranking as
`GET /next`). Response returns the claims that succeeded — possibly fewer than `n`
if the queue is short:

```json
{
  "active_goal": "boot-trace",
  "count": 5,
  "claimed": [
    {"claimed": true, "tu": "GameSource/Foo/Bar.cpp", "status": "in_progress",
     "owner": "adrian-codex-1", "lease_expires_at": "2026-06-14T12:00:00+00:00"}
  ]
}
```

### `POST /claims/{tu}/heartbeat`

Renews the current owner's lease.

Request:

```json
{
  "agent": "adrian-codex-1",
  "lease_seconds": 7200
}
```

### `DELETE /claims/{tu}`

Releases the current owner's claim and returns the TU to `todo`.

Request body:

```json
{
  "agent": "adrian-codex-1"
}
```

### `POST /tu/{tu}/compiled`

Marks a claimed TU as `compiled`.

Request:

```json
{
  "agent": "adrian-codex-1",
  "notes": "compile gate passed",
  "commit": "optional-git-commit",
  "files": ["b5-decomp/src/GameSource/Foo/Bar.cpp"]
}
```

### `POST /tu/{tu}/review`

Records the reviewer verdict. `pass` marks the TU `done`; `fail` returns it to
`in_progress` for the reporting agent.

Request:

```json
{
  "agent": "reviewer-or-owner",
  "verdict": "pass",
  "notes": "trivial; gate-only",
  "commit": "optional-git-commit"
}
```

### `POST /tu/{tu}/block`

Marks a TU `blocked`.

Request:

```json
{
  "agent": "adrian-codex-1",
  "reason": "Vendor code; exists in PC lib or vendor source."
}
```

### `POST /tu/{tu}/unblock`

Returns a blocked TU to `todo`.

### `POST /tu/{tu}/reset`

Returns a TU to `todo`, clears its owner/lease, resets every function in that TU to
`todo`, clears stored `completed_by`/`completed_at` attribution, and drops cached
file/function attribution for the TU destination path.

Request:

```json
{
  "agent": "adrian-codex-1",
  "notes": "returned to queue for rework"
}
```

### `GET /export/status`

Regenerates the committed `progress/status.json` from the live DB and returns it as
JSON. It is the inverse of `/admin/import`: it emits only the **durable** states the
workflow CLI would commit to git — `done`/`blocked`/`external` TUs (with `notes`) plus every
non-`todo` func status — and never the transient live layer (`in_progress`/`compiled`,
owners, leases).

Open read (the durable subset it returns is already visible in `/snapshot`). A CI job
in `BP-Decomp_Workflow` fetches this, writes it to `progress/status.json`, bumps the
`b5-decomp` submodule pointer, and commits — so decomp workers push only to `b5-decomp`
and never need write access to the workflow repo. Because `blocked` TUs leave no
distinguishing file, the server is the **only** authority that can fully reconstruct
status.json; a files-only reconcile can recover `done` but not `blocked`.

```json
{
  "tu": {
    "GameSource/Foo/Bar.cpp": {"status": "done"},
    "GameSource/Vendor/Baz.cpp": {"status": "blocked", "notes": "Vendor code; in PC lib"}
  },
  "func": {
    "Foo::Bar::Run": {"status": "reviewed"}
  }
}
```

Consumers should write it with `json.dump(..., indent=1, sort_keys=True)` to match the
byte layout the workflow's `sync_status` produces.

### `GET /snapshot?include_tus=true`

Returns status counts and, optionally, the TU table.

### `GET /events?after=0&limit=200`

Returns the append-only event log for polling dashboards or syncing local caches.

### `GET /events/stream?after=0`

Server-sent events stream used by the dashboard. It emits `work-event` messages
when new events are available and periodic `tick` messages so browsers refresh
even when a lease expiry changes state without a user action.

### `GET /api/audit/summary`

The evidence layer's totals: `funcaudit` (the latest glue audit: `paired`, `clean`,
`no_body`, `unpaired_no_file`, `weight` = high-signal findings, `verified_percent`,
`commit`, `author`, `generated_at`, per-category counts), `stubs` (the latest stub
inventory: `stubs`, `high`, `medium`, `low`, `live`, `console_lines`, `files`) and
`history` (one point per audited b5-decomp commit, oldest first). Read-only, no auth. The
workflow repo's scheduled reconcile reads `funcaudit.commit` to check that the server has
imported the audit of the current b5-decomp tip.

### `GET /api/audit/files?q=&category=&gaps=false&sort=weight&order=desc&limit=50&offset=0`

Per-file rollup of the latest glue audit (`file`, `functions`, `weight`, `no_body`,
`missing_case`, `extra_case`, `missing_event`, `missing_callee`, `missing_assert`,
`missing_string`, `uncited_data`). `category` keeps files with at least one item of that
category (`NO_BODY`, `MISSING_CASE`, `EXTRA_CASE`, `MISSING_EVENT`, `MISSING_CALLEE`,
`MISSING_ASSERT`, `MISSING_STRING`, `UNCITED_DATA`). `gaps=true` keeps files with at least one
high-signal finding (`weight > 0`): the Console gaps panel's "all files", which leaves out files
whose only findings are log strings or uncited data.

### `GET /api/audit/functions?file=...`

Every function with findings in one file: `name`, `addr` (X360), `line`, `flagged`,
`helpers`, `weight`, `findings` (category -> items), plus the file's `rollup` and the
`tu_id` whose destination is that file, when there is one.

### `GET /api/stubs/files?q=&tier=&live=false&sort=stubs&order=desc&limit=50&offset=0`

Per-file rollup of the latest stub inventory (`stubs`, `high`, `medium`, `low`, `live`,
`console_lines`). `live=true` keeps files with at least one stub a reconstructed body calls.

### `GET /api/stubs?file=...`

Every stub body in one file: `name`, `addr`, `line`, `tier`, `why`, `console_lines`,
`callers`, `live_callers`, plus the file's `rollup` and `tu_id`.

Both audits are produced by CI (`BP-Decomp_Workflow/.github/workflows/reconcile-status.yml`)
from `tools/re/funcaudit.py` / `tools/re/stubaudit.py` and read here from
`progress/funcaudit.json` / `progress/stubs.json` on every sync/import. `GET /api/tu`
carries the same data for one TU under `audit`, and `GET /dashboard/state` carries the
latest runs under `audit` (`funcaudit` and `stubs`, as above, without `history`): what the
Console gaps panel labels its filters with.

### `GET /dashboard/state`

Dashboard-optimized summary. It returns aggregate progress, active agents,
active work, blocked work, recent events, imported goals, and the next ranked
TUs without requiring the browser to pull the full TU table.

If local-git attribution is incomplete for the current `b5-decomp` revision, the
response includes `attribution_cache_warming: true` and schedules cache warming
in the background. A later request will pick up the warmed attribution data.

## `work.py` Integration

Committed source also updates the ledger through CI. Each commit pushed to `dev`
is dispatched to the queued workflow, which runs the source audits, builds
`progress/source_status.json`, and calls `POST /admin/source-status` with the admin
publisher token. Only exact, unambiguous scoped definitions without stub-inventory
findings count as new `recovered` functions; complete named TU sets can close
source-reconstruction gaps. This does not create a review verdict.

`GET /api/source-status` exposes the last reconciled source commit, input fingerprint,
timestamp and changes. Replays are idempotent and stale compare-and-swap revisions
are rejected. Claims, compiled work, semantic review blockers and later explicit
review decisions are preserved. Only automatically managed records are reopened
when their source disappears or becomes a stub candidate.

`POST /admin/sync` accepts `metadata_only: true` to refresh ledger membership before
source reconciliation without replaying an older status mirror. The reconciled
durable ledger is then exported and committed. The final metadata-only sync
publishes audits without replaying statuses over later live decisions. An hourly
freshness check repairs missed deliveries, failed publication, or changed inputs.
Executable instruction metrics continue to describe the most recently published build.

The server is **optional and invite-only**: the local workflow runs fully standalone and
is only coordinated when `WORK_SERVER` is set. Config lives in a repo-root `.env` (copy
`.env.example`), which `work` auto-loads — not shell exports. Only people given the URL
turn it on:

```
# .env (git-ignored; copy from .env.example). Leave WORK_SERVER unset to work locally.
WORK_SERVER=http://your-server:8765   # only if you were given a URL
WORK_AGENT=adrian-codex-1
```

```
work claim -n 1                 # checkout the next ready TU (atomic when a server is set)
work start "GameSource/Foo/Bar.cpp"   # or claim one specific TU by id
```

Mapping:

| Local command | Server call |
| --- | --- |
| `work next` | `GET /next` (preview only — reserves nothing) |
| `work claim [-n N]` | `POST /claims/next` (atomic checkout of the next N) |
| `work start <tu>` | `POST /claims` |
| `work submit <tu>` pass | local compile, then `POST /tu/{tu}/compiled` |
| `work review <tu> --verdict pass` | `POST /tu/{tu}/review` |
| `work block <tu>` | `POST /tu/{tu}/block` |
| `work unblock <tu>` | `POST /tu/{tu}/unblock` |
| `work reset-tu <tu>` | `POST /tu/{tu}/reset` |
| `work server-sync [--branch B]` | `POST /admin/sync` (reset=false) |
| `work server-update [--reconcile]` | refresh `class_homes.json` (+status) & push, then `POST /admin/sync` (reset=false) |
| `work server-reset [--to REF]` | `POST /admin/sync` with `reset=true` |

The local `ledger.sqlite` can remain a cache for dossiers, dependencies, and
offline work. The server exists to prevent duplicate claims.

## Two-store model and reverting

The server is **derived from** the workflow repo, not parallel to it. `progress/status.json`
is the durable record (the `done`/`blocked` states tied to committed code) and the seed
for both `/admin/sync` and a fresh `work bootstrap`. Live claims, leases, `owner`, the
transient `in_progress`/`compiled` states, and the event log are born on the server.

When `WORK_SERVER` is set, the workflow CLI writes only durable statuses into
`status.json` (no `owner`, no `in_progress`) so concurrent agents don't collide on git.

To revert everything to a known-good commit, run `work server-reset --to <ref>`: it
`git reset`s the workflow repo + `b5-decomp`, drops the local `ledger.sqlite` cache, and
re-seeds the server via `POST /admin/sync` with `reset=true`. The reset discards live
claims and the event log (claims are ephemeral; event history is not recoverable), so it
is the deliberate clean-slate path.

## Instruction-shape audit (`progress/asmaudit.json`)

The third evidence tier. `tools/re/asmaudit.py` runs in the workflow repo's build job (the only job
that has an exe) and compares every function of the built `Burnout_PC.exe` with the console's
machine code: named callees, conditional-branch count, integer and float constants. Tiers: A same
shape, B close, C diverges, T trivial; "not in exe" is a count. The ordinary import reads the file
when present (idempotent per build commit) and logs one `asm` event per build that moved the
tier-C count, blamed on the b5-decomp author of the commit the exe was built from.

- `GET /api/audit/summary` carries `asm` (latest run stats) and `asm_*` history points.
- `GET /api/asm/functions?file=` -- every paired function in the file with its score, counts, diff
  and notes (each function's `flags` lists its `[FLAG PC ...]` markers by kind), plus the file's
  `rollup`.
- `GET /api/tu` carries `audit.asm` (per function) and `audit.asm_rollup`.

The per-file and top lists (`/api/asm/files`, `/api/asm/top`) were removed on 2026-11-19 with the
dashboard's instruction-shape tab: byte matching now compares the code with ARTIST directly.

## Byte matching (`progress/bytematch.json`)

The native Xbox 360 tree (b5-decomp `x360`) compiled with the XDK and compared with ARTIST, one
verdict per ARTIST function: `exact`, `nonmatching` (with a 0-100 fuzzy score), `missing` (no
compiled body), `sdk` (an XDK library body) or `unnamed`. Published by the workflow repo's
`.github/workflows/bytematch.yml`; read on every sync/import, skipped when the content (less its
timestamp) was already imported. Each distinct summary appends one `bytematch_run` history row
and one `bytematch` event (`delta_exact`).

The following `/api/bytematch/` endpoints accept an optional `target` query parameter.
The default is `artist`. Other targets use independent databases and return HTTP 404
until they have measurements. Target names are the keys in `bp_work_server.project.BUILDS`.

- `GET /api/bytematch/history` returns `points` in import order over the full history.
  Source coverage uses `exact_bytes / bytes` or `exact / functions`. New runs also
  record `matched_bytes` and `image_bytes` for the whole executable. For the first 1,811 ARTIST runs,
  `bp_work_server/artist-history.json` groups the SDK and unnamed byte totals from
  archived workflow `progress/bytematch.json` reports by inventory. Each lookup requires
  the exact report timestamp, game byte and function counts, and SDK and unnamed
  function counts. The endpoint adds these sizes to the source totals on read.
  An unmatched report has a gap for unknown byte measurements. Whole-executable
  function coverage is `(exact + sdk) / (functions + sdk + unnamed)` and the
  source-only equivalent is `exact / functions`.
- `GET /api/bytematch/summary` -- `available`, `meta` (x360 head, verified commit, `behind`,
  toolchain), `totals` (`game`, `sdk`, `unnamed`, `objects`), `status_counts` (functions and bytes
  per verdict), `percent` (`exact_functions`, `exact_bytes`, `fuzzy_bytes`, `image_bytes`),
  `areas`, `recent` (newest first exact) and `history` (up to 365 recent runs).
- `GET /api/bytematch/functions?q=&status=&area=&source=&tu=&stale=&sort=size|score|name|artist|status|source|first_exact&order=&limit=&offset=`
  -- one row per ARTIST function: `artist`, `name`, `size`, `status`, `score`, `source`,
  `stale`, `area`, `tu`, `first_exact`. `q` matches the name, the address (with or without `0x`)
  and the source.
- `GET /api/bytematch/files?q=&stale=current|changed|deleted&sort=&order=&limit=&offset=` -- one
  row per measured native source with its rollup and `fuzzy` percent.
- `GET /api/bytematch/map?include_functions=` -- the X360 treemap, in `/api/progress-map`'s shape:
  the ledger's TUs as `units` with byte-match `status` (`matched`, `partial`, `compiled`, `missing`,
  `sdk`, `unnamed`), `recorded_funcs` = exact functions, `bytes` / `exact_bytes`, and per function
  `status`, `score`, `size`, `artist`, `source`. Gzipped.
- `GET /api/history` points carry `bm_exact`, `bm_nonmatching`, `bm_functions`, `bm_exact_bytes`,
  `bm_bytes`, `bm_commit`.

## Evolution: every ring over time (`snapshot` table, `GET /api/history`)

Before 2026-09-20 only the console evidence had a history; the three ledger rings were live
totals with no past. Every workflow import now records a `snapshot` row (the rings' totals:
`tu_total/done/compiled/in_progress/blocked/todo/linked`, `funcs_total/done/named_uncovered/
unidentified`, the workflow HEAD) unless the day already has one with the same totals. The
server also records one every day at 00:10 UTC on its own (and right after a start when the
day has none), so the series reaches today even when nothing was imported. The past was rebuilt from the
workflow repo's git history: `bp-work-server history-backfill <full clone> --out snaps.json`
imports the last ledger commit of every day into a throwaway store (91 days from 2026-06-11,
about three minutes), and `bp-work-server history-import snaps.json` loads the file (known
commits are skipped). `tu_linked` is `null` for days before the build script existed (2026-06-24).

- `GET /api/history/pc` returns PC snapshots through November 20, 2026 UTC, inclusive.
  The last substantive PC source change was `b5-decomp/dev` commit `d21192332d58`.
  Later imports can change the ledger without changing the port. They remain in
  the merged history. The byte-matching series has its own independent timeline.
- `GET /api/history?days=` -- `points` (oldest first; snapshots and byte-match runs merged, each
  source's latest values carried forward so every series is continuous; `ts` in UTC, `date`,
  `sources`, `commit` = workflow HEAD, the ring totals, `bm_commit` and the `bm_*` byte-match
  totals) and `series` (each key's natural total, or null). The console audits are not charted
  (since 2026-11-19): they are leads to check, listed by the Console gaps panel.
  Read-only, no auth. The dashboard's Evolution panel draws it: toggleable series grouped by ring,
  counts on one axis or each series as a share of its own total, 30/90/all-day ranges, hover
  tooltip; the choice is remembered per browser.

## Downloads: full game, exe-only update, quotas, nginx offload

Every published build has two artifacts: the full zip (assets merged with the exe) and the
exe-only bundle CI uploaded (`Burnout_PC.exe`, its DLLs, the `.cgsmap`), kept beside it as
`exe-<commit>-<sha12>.zip`. `BuildInfo` carries `update_url`, `bundle_size`, `bundle_sha256`
and `assets_changed` (asset manifest differs from the previous build; `null` for the first).

- `GET /download/latest`, `/download/{id}` -- the full game.
- `GET /download/latest/update`, `/download/{id}/update` -- the exe-only bundle.
- `downloads` counts downloaders: the first fresh start (no Range, or `bytes=0-`) of a build
  and kind by an address on a UTC day. Every start counts against the address's daily quota
  per kind: `BP_DL_FULL_PER_DAY` (3) and `BP_DL_UPDATE_PER_DAY` (30); beyond it the server
  answers 429 with `Retry-After: 86400`. HEAD is never counted and answers 429 once the quota
  is spent, so the page can ask before navigating. The address is `CF-Connecting-IP`, else
  the first `X-Forwarded-For`, else `X-Real-IP`, else the socket.
- `BP_DOWNLOADS_ACCEL=/_dl/`: the response carries only `X-Accel-Redirect: /_dl/<file>` and
  nginx streams the file from an `internal` location aliased to the downloads directory.
