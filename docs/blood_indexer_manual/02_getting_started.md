# Getting Started & 5-Minute Walkthrough

Start Blood Indexer, open its embedded Hero Navigator UI (`hnav`), create a full-text index, ingest documents with multi-value tags, and run ranked searches with filters and matched-term highlighting in under five minutes.

## Prerequisites

- A Hero workstation or node with `hero_router` and `hero_proc` running.
- `hindex` installed in `~/hero/bin/hindex` (built from this repository via `make run` or `make install`).
- `hnav` installed in `~/hero/bin/hnav` to open the desktop UI screens.

## Step 1: Build and Start the Service

From the `blood_indexer` repository root, build, install, and start `hindex` under `hero_proc`:

```bash
make run            # builds target/hindex, installs ~/hero/bin/hindex, and restarts under hero_proc
hindex --status     # exit code 0 = running, 3 = stopped
hindex --health     # verifies live daemon response
```

To run `hindex` directly in a terminal without `hero_proc` during local testing, stop the supervised instance first and launch the foreground server:

```bash
hindex --stop
hindex --server
```

## Step 2: Open the Indexer App in `hnav`

Blood Indexer embeds its six-screen happ (`indexer`) inside the `hindex` binary. Launch it in Hero Navigator from either the running service or your local checkout:

```bash
# From the running service (recommended)
hnav --app blood_indexer/indexer --light

# Or directly from a local repository checkout
hnav --app services/hero_indexer/happs2/indexer --light
```

The window opens on the **Databases** screen with a persistent database selector bar across the top and six navigation sections on the left: **Databases**, **Schema Builder**, **Documents Browser**, **Search Workbench**, **Index Maintenance**, and **Server Health**. Press `Cmd+K` (`Ctrl+K` on Linux) at any time to open **Quick Jump & Search** across databases, schema fields, and matching documents.

## Step 3: Seed a Sample Index or Create Your Own

### Option A — One-Click Sample Database

Click **Seed Sample DB** in the top-right toolbar of the **Databases** screen. Blood Indexer creates the `sample` database (`id`, `title`, `body`) and commits five starter documents immediately. The call is idempotent, so clicking it again safely returns the existing database metadata.

### Option B — Create a Custom Full-Text Index

1. Click **+ Create Database** on the **Databases** screen.
2. Enter a database name such as `knowledge_base` (the modal previews server normalization to lowercase `[a-z0-9_]`).
3. Pick a quick schema template (**Articles / CMS**, **E-commerce**, **Code Symbols**, or **Logs & Events**) or add custom fields:
   - `id` (`str`, Stored + Indexed, tokenizer `raw`) — unique key eligible for atomic `doc_upsert`.
   - `title` and `body` (`text`, Stored + Indexed, tokenizer `default`) — full-text searchable fields.
   - `category` (`str`, Stored + Indexed + Fast) and `tags` (`str`, Stored + Indexed) — exact filter/facet fields.
   - `published_at` (`date`, Stored + Indexed + Fast) and `views` (`u64`, Stored + Indexed + Fast) — range-filterable and sortable columns.
4. Click **Create Database**. Schemas are sealed on disk upon creation and cannot be mutated in place.

## Step 4: Index Documents and Commit

1. Click **Documents Browser** in the left sidebar and verify `knowledge_base` is selected in the top `DB:` selector.
2. Click **+ Add / Import Docs** to open the three-tab ingestion modal:
   - **Single Document (`doc_add`):** fill fields via Schema Form Mode (including comma-separated multi-value fields such as `tags: segments, bm25, performance`) or switch to Raw JSON Mode.
   - **Batch Import (`doc_add_batch`):** paste a JSON array or `.jsonl` stream, or load a file from disk. The whole batch is validated atomically before any document is written.
   - **Atomic Upsert (`doc_upsert`):** replace an existing document by its indexed `str`, `u64`, or `i64` key in a single operation.
3. Leave **Commit immediately (`index_commit`)** checked and click **Add Document** (or **Import Documents**).

> **Visibility Rule:** Documents added without committing remain in the RAM write buffer and are invisible to searches until `index_commit` runs. If you uncheck immediate commit during bulk loads, click **Commit & Reload** in the toolbar (or visit **Index Maintenance**) once your batch finishes.

## Step 5: Run Full-Text Queries with Filters and Highlighting

1. Click **Search Workbench** in the sidebar.
2. Keep **Leaf Query** selected, choose `match (BM25 full-text)` as the **Leaf Type**, pick `title` or `body` as the **Target Field**, type `search`, and press `Enter` (or click **Run Search**).
3. Inspect the ranked results:
   - The **Metrics Strip** reports `total_hits`, server execution latency (`took_ms`), and the highest BM25 relevance score.
   - Each hit card shows its rank, BM25 score bar, stored scalar fields with **matched terms highlighted inline**, and multi-value `tags` pills.
   - The right-hand **Wire DocSearchReq Payload** panel displays the exact JSON-RPC request body ready to copy into scripts or services.
4. Switch the Query Composer to **Boolean Composer** to combine a full-text `MUST` clause (`body = "segments"`), an exact category/tag filter (`MUST` `term` on `category = "guides"` or `tags = "bm25"`), and a numeric or date range (`MUST` `range` on `views >= 2000` or `published_at >= 2026-11-01T00:00:00Z`).

## Equivalent 4-Call JSON-RPC Walkthrough

Every action in the UI maps 1-to-1 to JSON-RPC calls through `hero_router` on `~/hero/var/sockets/local/hero_router/rpc.sock`:

```bash
SOCK="$HOME/hero/var/sockets/local/hero_router/rpc.sock"

# 1. Create the index
curl -s --unix-socket "$SOCK" http://localhost/local/blood_indexer/api/db/rpc \
  -H 'content-type: application/json' \
  -d '{"jsonrpc":"2.0","id":1,"method":"db_create","params":{"req":{"db":"notes","fields":[
    {"name":"id","field_type":"str","stored":true,"indexed":true,"fast":false,"tokenizer":"raw"},
    {"name":"title","field_type":"text","stored":true,"indexed":true,"fast":false,"tokenizer":"default"},
    {"name":"tags","field_type":"str","stored":true,"indexed":true,"fast":false,"tokenizer":"raw"},
    {"name":"views","field_type":"u64","stored":true,"indexed":true,"fast":true,"tokenizer":""}
  ]}}}'

# 2. Add a document with multi-value tags
curl -s --unix-socket "$SOCK" http://localhost/local/blood_indexer/api/docs/rpc \
  -H 'content-type: application/json' \
  -d '{"jsonrpc":"2.0","id":2,"method":"doc_add","params":{"req":{"db":"notes","document":{
    "fields":{"id":"n1","title":"Fast Full-Text Search in Blood","views":"120"},
    "multi_fields":{"tags":["blood","search","segments"]}
  }}}}'

# 3. Commit so searches see the new segment
curl -s --unix-socket "$SOCK" http://localhost/local/blood_indexer/api/docs/rpc \
  -H 'content-type: application/json' \
  -d '{"jsonrpc":"2.0","id":3,"method":"index_commit","params":{"db":"notes"}}'

# 4. Search with a boolean filter and sort by views descending
curl -s --unix-socket "$SOCK" http://localhost/local/blood_indexer/api/docs/rpc \
  -H 'content-type: application/json' \
  -d '{"jsonrpc":"2.0","id":4,"method":"doc_search","params":{"req":{
    "db":"notes","limit":10,"sort":{"field":"views","descending":true},
    "query":{"boolean":{
      "must":[{"type":"match","field":"title","value":"search"}],
      "should":[{"type":"term","field":"tags","value":"blood"}]
    }}
  }}}'
```
