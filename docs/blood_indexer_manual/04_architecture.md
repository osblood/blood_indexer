# Architecture & Performance

Blood Indexer is organized as five standalone Blood libraries plus a thin RPC and CLI server package. The engine replaces Tantivy with a compact immutable segment format featuring 128-document block-max BM25 scoring, LZ4-compressed document storage, and lock-free snapshot reads.

## Modular Engine Structure

```mindmap
# Blood Indexer (hindex)
- Core Libraries (service-agnostic)
  - lib/words
    - Tokenization & ASCII lowercasing
    - Snowball English stemmer
  - lib/segments
    - Sorted term dictionary
    - 128-doc block-max postings
    - Phrase position streams
    - Fast numeric & date columns
    - LZ4 document store
  - lib/fulltext
    - Atomic manifest & commits
    - Snapshot views for readers
    - 30s settle background merges
  - lib/indexes
    - Multi-database registry
    - 64-index LRU cache
  - lib/typed
    - Wire text coercion (int, float, date, JSON)
- Service & UI (server/)
  - db / docs / system OpenRPC domains
  - rpc_bin.sock binary server
  - Embedded 6-screen happs2/indexer UI
  - Standard CLI (--server, --start, --status)
```

Because the five libraries under `lib/` have zero dependency on RPC or Hero networking, other Blood apps can embed full-text search directly in four lines of code (`fulltext.Index.create`, `add`, `commit`, `search`).

## Service Domains

Applications call Blood Indexer through `hero_router` JSON-RPC at `/local/blood_indexer/api/<domain>/rpc` or directly over the binary Unix socket `~/hero/var/sockets/local/blood_indexer/rpc_bin.sock`. No TCP or UDP ports are opened.

<!-- mdbooklet:avoid-break-start -->
| Domain | Purpose | Key Methods |
|---|---|---|
| `db` | Create, list, inspect, seed, close, and delete search databases and schemas. | `db_create`, `db_list`, `db_info`, `db_schema_get`, `db_seed_sample`, `db_close`, `db_delete` |
| `docs` | Ingest, batch-import, atomically upsert, delete, commit, count, and search documents. | `doc_add`, `doc_add_batch`, `doc_upsert`, `doc_delete`, `index_commit`, `index_reload`, `doc_search`, `doc_count` |
| `system` | Monitor daemon liveness, uptime, database/document totals, and run graceful admin shutdown. | `ping`, `system_stats`, `system_shutdown` |
<!-- mdbooklet:avoid-break-end -->

## Capabilities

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

## On-Disk Layout and Commit Safety

Each database lives in its own directory under `$PATH_VAR/blood_indexer/<db>/`:

| File Pattern | Role |
|---|---|
| `index.json` | Manifest declaring the immutable schema, current commit `stamp`, next segment ID, and active segment list. Updated via write-to-temp + atomic rename. |
| `<n>.seg` | Immutable segment file containing the sorted term dictionary, 128-doc packed posting blocks (with per-block upper-bound BM25 scores), phrase positions, fast columns, and LZ4-compressed stored documents. |
| `<n>.<m>.del` | Deletion bitset tracking which documents inside segment `<n>` remain alive after delete/upsert commits. |
| `lock` | Exclusive non-blocking file lock preventing two processes from mutating the same index directory concurrently. |

Every `doc_search` grabs a shared reference to the newest `View` snapshot before touching disk. Commits and background merges create brand-new segment files and swap in a new `View` atomically, so readers never wait for writers and never observe partial commits.

## Compatibility with Rust `hero_indexer`

Blood Indexer is a drop-in RPC replacement for `hero_indexer` validated across more than 63,000 randomized differential compatibility calls. Keep three operational points in mind when migrating:

- **Separate on-disk storage:** Blood Indexer stores its own immutable segment format in `~/hero/var/blood_indexer` and does not read Tantivy index files. Data owners re-index documents into Blood Indexer after switching.
- **Immediate visibility after commit:** Every `doc_search` captures a snapshot of the latest committed segments automatically. `index_reload` is preserved for full contract compatibility and succeeds as a fast schema check.
- **Deliberate behavioral improvements:** Unbounded `range` queries return every document that carries a value; `fuzzy` with `prefix: true` matches prefix-anchored typos as specified in the contract; `doc_count` on multi-word sloppy phrases matches `doc_search` exactly; and invalid queries return consistent validation errors rather than failing the transport.

## Measured Performance vs. Rust Tantivy

Measured in containers on four shared CPU cores across **200,000 documents** (each with a title, 20–120 words of body text, a tag, a number, and a date) with 8 concurrent callers (`×8`). Because per-second throughput fluctuates under host load, compare **CPU microseconds per call** first.

```chart
type  = "bar"
title = "Query CPU Cost at 8x Concurrency (microseconds per call — lower is better)"
x     = ["Freq word", "Prefix", "Fuzzy d=1", "3-word OR", "8-word OR", "Sort num"]

[[series]]
name = "Rust Tantivy (us)"
data = [2363, 2318, 6534, 3224, 4705, 1999]

[[series]]
name = "Blood Indexer (us)"
data = [278, 277, 2078, 1098, 2180, 576]
```

On heavy dictionary-scanning queries the advantage is even larger: `fuzzy` at edit distance 2 drops from **57,407 µs** (Rust) to **9,334 µs** (Blood, **6.2×** faster CPU), and `regex` drops from **218,147 µs** to **13,388 µs** (**16.3×** faster CPU).

```chart
type  = "bar"
title = "Resource Footprint on 200k Documents (MB — lower is better)"
x     = ["Binary size", "Private RAM (post-add)", "Private RAM (post-search)", "Disk size"]

[[series]]
name = "Rust Tantivy (MB)"
data = [15.2, 89, 225, 131]

[[series]]
name = "Blood Indexer (MB)"
data = [2.6, 23, 42, 120]
```

<!-- mdbooklet:page-break -->

<!-- mdbooklet:avoid-break-start -->
| Metric (200,000 Documents) | Rust `hero_indexer` | Blood Indexer (`hindex`) |
|---|--:|--:|
| Bulk ingestion (200k docs, 1,000/batch) | 5.9 s wall / 9.6 s CPU | **3.1 s wall / 2.2 s CPU** |
| Startup to first answered RPC | 13 ms | **5 ms** |
| Single frequent-word query (`×8`, CPU) | 2,363 µs (p99 11.8 ms) | **278 µs (p99 5.1 ms)** |
| Prefix query (`×8`, CPU) | 2,318 µs (p99 13.8 ms) | **277 µs (p99 4.5 ms)** |
| Private heap memory after searches | 225 MB | **42 MB** |
| On-disk index size | 131 MB | **120 MB** |
| Compiled binary size | 15.2 MB | **2.6 MB** |
<!-- mdbooklet:avoid-break-end -->

> **Why Not a General Key-Value Store?** Benchmarking Blood's general `kv` store on 100,000 documents required **51 MB** on disk (vs. **15 MB** for Blood Indexer segments) and **0.50 ms** for a frequent-word lookup (vs. **0.09 ms**), even without BM25 scoring or document lengths. Purpose-built block-max segments skip most posting blocks when retrieving top-k hits.

<!-- mdbooklet:page-break -->
