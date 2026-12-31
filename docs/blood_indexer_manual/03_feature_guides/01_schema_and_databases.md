# Schema Design & Databases

Every Blood Indexer database has an explicit, immutable schema defined at creation time. Choosing the right field types and flags (`stored`, `indexed`, `fast`) determines which query types work, whether atomic upserts are possible, and how compact the on-disk segments remain.

<!-- mdbooklet:image width="100%" align="center" caption="Schema Inspector in Hero Navigator: declared fields, Stored/Indexed/Fast badges, permitted query leaf types, and atomic upsert eligibility." -->
![Schema Inspector](../img/02_schema_inspector.png)

## Field Flags: Stored, Indexed, and Fast

Each field declaration combines three independent boolean flags (omitted flags default to `false`):

- **`stored`:** Persists the original value in the LZ4-compressed document store so `doc_search` returns it in each hit's `doc` (and `multi_doc`) map. Set `stored = false` on large search-only fields you never need returned in hit payloads.
- **`indexed`:** Writes terms into the inverted index postings lists so the field can be queried with `match`, `term`, `phrase`, `fuzzy`, `prefix`, or `regex`.
- **`fast`:** Writes a compact columnar array for `u64`, `i64`, `f64`, and `date` fields. Required for `sort` and for fast columnar `range` queries (`gt`, `gte`, `lt`, `lte`). Setting `fast` on `text`, `str`, `bool`, `ip`, `json`, or `bytes` is accepted for contract compatibility and shown in schema inspection, but has no columnar effect.

<!-- mdbooklet:page-break -->

## Supported Field Types

Blood Indexer supports ten schema field types. On the wire, all field values are passed as strings and coerced cleanly into their typed on-disk representation.

<!-- mdbooklet:avoid-break-start -->
| `field_type` | On-Disk Meaning | Tokenizer | Range & Sort (`fast`) | Upsert Key (`doc_upsert`) |
|---|---|---|---|---|
| `text` | Full-text tokenized string with term frequencies and word positions | `default` (or `raw` → persisted as `str`) | No | No |
| `str` | Exact un-tokenized string key (case-sensitive verbatim match) | `raw` | No | Yes (when `indexed`) |
| `u64` | 64-bit unsigned integer | None | Yes | Yes (when `indexed`) |
| `i64` | 64-bit signed integer | None | Yes | Yes (when `indexed`) |
| `f64` | 64-bit IEEE floating-point number | None | Yes | No |
| `date` | UTC timestamp (`RFC 3339` on wire, microsecond precision on disk; sorts by whole seconds) | None | Yes | No |
| `bool` | Boolean flag (`"true"` or `"false"`) | None | No | No |
| `ip` | IPv4 or IPv6 network address | None | No | No |
| `json` | Structured JSON object text | `default` or `raw` | No | No |
| `bytes` | Raw binary payload (Base64-encoded on wire) | None | No | No |
<!-- mdbooklet:avoid-break-end -->

> **Raw Text Normalization:** A `text` field declared with `tokenizer = "raw"` is stored on disk as `field_type = "str"`. Subsequent `db_schema_get` calls report it as `str`.

## Designing Schemas for Real Workloads

The **Create Search Database** modal in `hnav` ships with four starter templates you can customize before creation:

<!-- mdbooklet:avoid-break-start -->
| Template | Typical Use Case | Key Fields |
|---|---|---|
| **Articles / CMS** | Documentation, blogs, knowledge bases | `id` (`str`), `title` & `body` (`text`), `published_at` (`date`, fast), `views` (`u64`, fast) |
| **E-commerce** | Product search with price/stock filters | `sku` (`str`), `name` & `description` (`text`), `category` (`str`), `price` (`f64`, fast), `in_stock` (`bool`) |
| **Code Symbols** | Source navigation and symbol search | `symbol_id` (`str`), `symbol` (`text`), `path` (`str`), `kind` (`str`), `line` (`u64`, fast) |
| **Logs & Events** | Operational log analysis and incident triage | `event_id` (`str`), `timestamp` (`date`, fast), `level` & `service` (`str`), `client_ip` (`ip`), `message` (`text`), `meta` (`json`) |
<!-- mdbooklet:avoid-break-end -->

### Schema Immutability and Evolution

Schemas are sealed in `<db>/index.json` when `db_create` runs. To add, remove, or change a field type or flag:

1. Create a new versioned database (for example, `knowledge_base_v2`).
2. Re-index your documents into the new database and run `index_commit`.
3. Point callers to the new database name, then delete the old index with `db_delete`.

The **Schema Inspector** screen also provides one-click **Copy Rust Type**, **Copy JSON**, and **Export Schema** actions plus a live **Tokenizer Preview** to verify how `default` tokenization splits and lowercases sample text.

## Database Lifecycle and Memory Limits

Blood Indexer manages any number of databases on disk under `$PATH_VAR/blood_indexer/<db>/` and normalizes requested names to lowercase `[a-z0-9_]`.

- **64-Index LRU Cache:** At most 64 databases stay open in memory simultaneously. When a 65th database is accessed, Blood Indexer commits and closes the least-recently-used handle transparently.
- **Manual RAM Release (`db_close`):** Commits any pending writes for the target database and unloads its in-memory handles while leaving all segment files untouched on disk. The next search or write reopens it automatically.
- **Permanent Deletion (`db_delete`):** Closes the database and deletes its folder from disk immediately. In `hnav`, deletion requires typing the exact database name into the confirmation dialog.

<!-- mdbooklet:page-break -->
