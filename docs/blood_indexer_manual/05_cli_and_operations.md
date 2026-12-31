# CLI & Service Operations

Blood Indexer ships as a single self-contained binary (`hindex`) that handles both the background RPC daemon (`--server`) and day-to-day operational commands under `hero_proc`. All operational telemetry and graceful shutdown controls are also available visually on the **Server Health** screen in `hnav`.

<!-- mdbooklet:image width="100%" align="center" caption="Server Health & Administration in Hero Navigator: live ping status, uptime, context telemetry, endpoint paths, and admin-only graceful shutdown." -->
![Server Health](img/06_server_health.png)

## Sockets, Storage Paths, and Security

Blood Indexer opens **zero TCP or UDP ports**. All communication stays strictly on Unix domain sockets mediated by `hero_router`:

- **Binary RPC socket:** `$PATH_SOCKETS/local/blood_indexer/rpc_bin.sock` (typically `~/hero/var/sockets/local/blood_indexer/rpc_bin.sock`).
- **JSON-RPC via `hero_router`:** `POST /local/blood_indexer/api/{db,docs,system}/rpc` on `~/hero/var/sockets/local/hero_router/rpc.sock`.
- **Index data root:** `$PATH_VAR/blood_indexer/<db>/` (defaults to `~/hero/var/blood_indexer/<db>/`).
- **Admin access control:** Calling `system_shutdown` requires the caller to be the local box or an admin peer authorized on `hero_router`; unauthorized callers receive a `Forbidden` error (`-32054`).

<!-- mdbooklet:page-break -->

## `hindex` Command-Line Reference

Run `hindex --help` to verify available flags on your installed binary. The commands `--status`, `--list`, `--health`, `--version`, and `--info` also accept `--json` for machine-readable output.

<!-- mdbooklet:avoid-break-start -->
| Command | Purpose |
|---|---|
| `hindex --server` | Run the Blood Indexer daemon in the foreground until `SIGTERM` / `SIGINT` or `system_shutdown`. |
| `hindex --start` | Start the service under `hero_proc` (or in `screen` when `hero_proc` is unavailable; add `--screen` to force `screen`). |
| `hindex --stop` | Stop the running service cleanly, committing any buffered writes first. |
| `hindex --restart` | Stop and start the service under `hero_proc`. |
| `hindex --status` | Check whether the service is running. Exit code `0` = running, `3` = stopped. |
| `hindex --health` | Query live health from the running daemon. |
| `hindex --logs [-n 200] [-f]` | Print the last `N` log lines or stream logs continuously with `-f`. |
| `hindex --register` | Register `hindex` with `hero_proc` without starting it immediately. |
| `hindex --delete` | Stop the service and unregister it from `hero_proc`; on-disk index data and binary stay intact. |
| `hindex --list` | List all running instances of `hindex`. |
| `hindex --version` / `--info` | Print service version, commit hash, and identity metadata. |
| `hindex --meta` | Emit embedded schemas, `happs`, `happs2`, and flows as JSON. |
<!-- mdbooklet:avoid-break-end -->

## Repository Make Targets

From the `blood_indexer` repository root, standard `Makefile` and `repo.mk` targets cover building, testing, running, and documentation:

<!-- mdbooklet:avoid-break-start -->
| Make Target | What It Runs |
|---|---|
| `make build` / `make release` | Build debug (`--dev`) or optimized `target/hindex` binary after generating bindings from `oschemas`. |
| `make install` | Build optimized binary and atomically install to `~/hero/bin/hindex`. |
| `make run` | Build, install, and restart `hindex` under `hero_proc`. |
| `make check` | Run `gen`, `gen-check`, linter, unit tests, and Blood type check. |
| `make test-integration` | Run lifecycle, `SIGKILL` crash-recovery, 32-caller concurrency, and background merge tests against the live service. |
| `make test-compat` | Run differential compatibility suite against Rust `hero_indexer` in containers. |
| `make test-screens` | Verify every `happs2/indexer` screen opens and interactive flows succeed via `hnav`. |
| `make docs-check` / `make docs-build` | Validate manual chapter order (`hdocs check`) and build PDF + ebook (`hdocs build --strict`). |
<!-- mdbooklet:avoid-break-end -->

<!-- mdbooklet:page-break -->

## Backup, Recovery, and Troubleshooting

### Durability Guarantees

- **Clean stop (`hindex --stop`, `SIGTERM`, `system_shutdown`):** Stops accepting new calls, waits for any running merge to finish, commits all dirty write buffers to disk, removes the socket file, and exits cleanly.
- **Hard crash (`kill -9` / power loss):** Every committed `index_commit` batch is atomic on disk via temp-file + rename of `index.json`. Uncommitted RAM buffer writes are lost; no index can end up half-written or corrupt.
- **Backups:** To take a consistent filesystem backup of a database, run `index_commit` followed by `db_close` (which flushes pending writes and releases the `lock` file), copy `$PATH_VAR/blood_indexer/<db>/`, and let subsequent traffic reopen it automatically.

### Common Operational Checks

<!-- mdbooklet:avoid-break-start -->
| Symptom | Likely Cause | Resolution |
|---|---|---|
| Newly added documents are missing from `doc_search` | Writes are still buffered in RAM | Call `index_commit` (or enable **Commit immediately** in the Documents Browser). |
| `doc_upsert` fails with `InvalidParams` | Key field is tokenized `text` or value does not match `document.fields[key]` | Use an indexed `str`, `u64`, or `i64` field and ensure `fields[key]` equals the upsert value. |
| `range` or `sort` query rejected | Field is missing `fast = true` or has an unsupported type | Recreate the index with `fast = true` on `u64`, `i64`, `f64`, or `date`. |
| `hnav` shows **Cannot reach blood_indexer** | Daemon is stopped or socket is missing | Run `hindex --status`, inspect `hindex --logs -n 100`, and restart via `hindex --start`. |
<!-- mdbooklet:avoid-break-end -->
