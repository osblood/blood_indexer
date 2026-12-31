# Documents & Index Maintenance

Blood Indexer separates fast buffered writes from crash-safe disk commits. Understanding how single inserts, batch imports, atomic upserts, deletions, and background segment merges interact keeps ingestion fast and search results predictable.

<!-- mdbooklet:image width="100%" align="center" caption="Documents Browser in Hero Navigator: tabular document view, exact-term and full-text filters, scalar fields, and preserved multi_doc arrays." -->
![Documents Browser](../img/03_documents_browser.png)

## Document Structure (`fields` and `multi_fields`)

Every document passed to `doc_add`, `doc_add_batch`, or `doc_upsert` contains two maps:

- **`fields` (`{str: str}`):** Single scalar values keyed by schema field name. An empty string (`""`) leaves non-text fields unset.
- **`multi_fields` (`{str: [str]}`):** Multiple values for the same field name (such as tags, authors, or category labels). A field name must appear in either `fields` or `multi_fields`, never both.

When a document is returned in `doc_search`, single-valued fields appear in `doc`, while fields with more than one value are preserved intact in `multi_doc` (and `doc` carries the last value for convenience).

## Four Ways to Write and Remove Documents

<!-- mdbooklet:avoid-break-start -->
| Operation | RPC Method | Behavior & Guarantees |
|---|---|---|
| **Single insert** | `doc_add` | Validates against the schema, appends to the RAM write buffer, and returns the monotonic `opstamp`. |
| **Batch import** | `doc_add_batch` | Validates the entire batch atomically before writing — one invalid document rejects the whole batch with its index. Returns `{count, opstamp}`. |
| **Atomic upsert** | `doc_upsert` | Deletes any existing documents matching an indexed `str`, `u64`, or `i64` key and inserts the replacement in one writer step. The replacement document must contain the same key value. |
| **Delete by term** | `doc_delete` | Marks all documents matching an exact indexed term for removal. Matching zero documents succeeds cleanly. On tokenized `text` fields, `doc_delete` matches a single token, not a multi-word string. |
<!-- mdbooklet:avoid-break-end -->

In the **Documents Browser** UI, click **+ Add / Import Docs** to switch between **Single Document**, **Batch Import** (supporting both JSON arrays and `.jsonl` files), and **Atomic Upsert**, with live client-side schema validation before submission. The **Delete by Term…** dialog runs a pre-flight `doc_count` so you see exactly how many committed documents will be removed before confirming.

## Write Durability Pipeline and Segment Compaction

Blood Indexer follows a three-stage visibility model exposed directly in the **Index Maintenance** screen:

1. **RAM Write Buffer:** `doc_add`, `doc_add_batch`, `doc_upsert`, and `doc_delete` append to the in-memory segment builder (automatically spilling to temporary staged segments when buffered data exceeds 50 MB). Uncommitted writes are **not** visible to `doc_search` or `doc_count`, and are lost if the process is killed with `SIGKILL`.
2. **Disk Commit Point (`index_commit`):** Flushes buffered documents to a new immutable `.seg` file, writes any deletion bitsets (`.del`), writes a new manifest under a temporary filename, and atomically renames it to `index.json`. Returns the commit `opstamp` (or `0` when nothing was pending).
3. **Search Reader Visibility:** Every search after `index_commit` immediately sees the new manifest snapshot while in-flight searches finish safely on the snapshot they started with. Calling `index_reload` is safe and supported for Rust `hero_indexer` compatibility.

<!-- mdbooklet:image width="100%" align="center" caption="Index Maintenance in Hero Navigator: three-stage durability pipeline, storage footprint, and lifecycle controls." -->
![Index Maintenance](../img/05_index_maintenance.png)

### Background Segment Merging

Every second, the daemon checks open indexes for small neighboring segments that have settled for at least **30 seconds** after their commit. When **8 or more** small segments accumulate, Blood Indexer merges them in the background into a compacted segment, reclaiming space from deleted tombstones without blocking concurrent searches or commits. Graceful shutdown (`SIGTERM`, `SIGINT`, `hindex --stop`, or `system_shutdown`) waits for any active merge to stop cleanly and commits all pending write buffers before exit.
