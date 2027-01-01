# Overview & Capabilities

**Blood Indexer** (`blood_indexer`, binary `hindex`) is the native full-text search service for the Hero stack, written in the Blood language with a purpose-built segment engine in place of Tantivy. It implements the exact `hero_indexer` OpenRPC contract across the `db`, `docs`, and `system` domains, while shipping as a single 2.6 MB binary that starts in 5 ms and embeds its own six-screen Hero Navigator app (`indexer`).

> **Part of Hero OS.** [Hero OS](https://bloodos.twin.tf/hero-os/) is all our apps together: one place to work for people and agents, on a machine that is yours. `hindex` is one of them.

<!-- mdbooklet:image width="100%" align="center" caption="Blood Indexer Databases Overview in Hero Navigator (hnav): live KPI cards, index list, and selected database schema inspector." -->
![Databases Overview](img/01_databases_overview.png)

## Service Domains

Applications call Blood Indexer through `hero_router` JSON-RPC at `/local/blood_indexer/api/<domain>/rpc` or directly over the binary Unix socket `~/hero/var/sockets/local/blood_indexer/rpc_bin.sock`. No TCP or UDP ports are opened.

<!-- mdbooklet:avoid-break-start -->
| Domain | Purpose | Key Methods |
|---|---|---|
| `db` | Create, list, inspect, seed, close, and delete search databases and schemas. | `db_create`, `db_list`, `db_info`, `db_schema_get`, `db_seed_sample`, `db_close`, `db_delete` |
| `docs` | Ingest, batch-import, atomically upsert, delete, commit, count, and search documents. | `doc_add`, `doc_add_batch`, `doc_upsert`, `doc_delete`, `index_commit`, `index_reload`, `doc_search`, `doc_count` |
| `system` | Monitor daemon liveness, uptime, database/document totals, and run graceful admin shutdown. | `ping`, `system_stats`, `system_shutdown` |
<!-- mdbooklet:avoid-break-end -->

<!-- mdbooklet:page-break -->

## What Blood Indexer Does

Blood Indexer lets Hero services, flows, and end users store structured documents, index them for sub-millisecond retrieval, and query them interactively or over RPC. Every index is isolated in its own folder under `~/hero/var/blood_indexer/<db>/` and never interferes with an existing Rust `hero_indexer` installation.

<!-- mdbooklet:avoid-break-start -->
| Capability | Summary |
|---|---|
| **Full-text search** | BM25-ranked `match` queries, exact `term`, `phrase` with configurable word-gap `slop`, `prefix`, `regex`, and typo-tolerant `fuzzy` queries (Levenshtein edit distance 1–2). |
| **Structured filtering & sorting** | Columnar `fast` fields on `u64`, `i64`, `f64`, and `date` columns power range filters (`gt`, `gte`, `lt`, `lte`) and deterministic ascending/descending pagination. |
| **Boolean & boosted queries** | Compose `must` (AND), `should` (OR / relevance boost), and `must_not` (NOT) clauses, or wrap any leaf query in a score multiplier (`boost`). |
| **Multi-value fields** | Store and search arrays of values per field via `multi_fields`, returned intact in `multi_doc` alongside scalar fields. |
| **Crash-safe durability** | Writes buffer in RAM until `index_commit` flushes a new immutable segment and atomically renames `index.json`. Graceful shutdown commits pending buffers automatically. |
| **Zero-downtime compaction** | Eight or more small neighboring segments merge in the background ~30 seconds after commit without blocking concurrent searches. |
| **Built-in native UI** | Six interactive Hero Navigator screens (`Databases`, `Schema Builder`, `Documents Browser`, `Search Workbench`, `Index Maintenance`, `Server Health`) embedded directly in `hindex`. |
<!-- mdbooklet:avoid-break-end -->

## Compatibility with Rust `hero_indexer`

Blood Indexer is a drop-in RPC replacement for `hero_indexer` validated across more than 63,000 randomized differential compatibility calls. Keep three operational points in mind when migrating:

- **Separate on-disk storage:** Blood Indexer stores its own immutable segment format in `~/hero/var/blood_indexer` and does not read Tantivy index files. Data owners re-index documents into Blood Indexer after switching.
- **Immediate visibility after commit:** Every `doc_search` captures a snapshot of the latest committed segments automatically. `index_reload` is preserved for full contract compatibility and succeeds as a fast schema check.
- **Deliberate behavioral improvements:** Unbounded `range` queries return every document that carries a value; `fuzzy` with `prefix: true` matches prefix-anchored typos as specified in the contract; `doc_count` on multi-word sloppy phrases matches `doc_search` exactly; and invalid queries return consistent validation errors rather than failing the transport.
