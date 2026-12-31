# Search Workbench & Query Guide

Blood Indexer supports eight leaf query types, single-level boolean composition (`must`, `should`, `must_not`), score boosting, fast-field sorting, and offset/limit pagination. The **Search Workbench** in `hnav` lets you build every query shape visually, inspect BM25 scores and highlighted matches, and copy the exact JSON-RPC payload.

<!-- mdbooklet:image width="100%" align="center" caption="Search Workbench in Hero Navigator: BM25 match query, latency and score KPIs, inline term highlighting, and generated Wire DocSearchReq JSON." -->
![Search Workbench](../img/04_search_workbench.png)

## Matched-Term Highlighting and Hit Inspection

In the **Search Workbench**, tokens matching your active `match`, `phrase`, `term`, or boolean `must`/`should` terms are highlighted directly inside each hit card's stored fields. Click **Inspect** on any hit to open the full scalar + `multi_doc` + raw JSON drawer, click **Open in Docs →** to jump directly to that record in the Documents Browser, or click **Copy RPC JSON** on the right-hand **Wire DocSearchReq Payload** card to reuse the query verbatim in code.

<!-- mdbooklet:page-break -->

## Leaf Query Types

Every `QuerySpec` evaluates one shape in precedence order: `boost` → `boolean` → `leaf` → match-all. Use the table below to choose the right `QueryLeaf.type`:

<!-- mdbooklet:avoid-break-start -->
| Leaf Type | Target Fields | Parameters Used | What It Matches |
|---|---|---|---|
| `all` | None | *(none)* | Every live document in the database (constant score). |
| `match` | `text`, `json` | `field`, `value`, optional `boost` | Tokenized full-text query scored with BM25; English stemming and case folding apply. |
| `term` | Any `indexed` field | `field`, `value` | Exact single-token match without splitting (ideal for `str` keys, categories, tags, booleans, and numbers). |
| `phrase` | `text`, `json` | `field`, `value`, optional `slop` | Ordered sequence of words. `slop = 0` requires adjacent words; `slop > 0` allows up to `slop` intervening word positions. |
| `fuzzy` | `text`, `str` | `field`, `value`, `distance` (`1` or `2`), optional `prefix` | Typo-tolerant Levenshtein match within 1 or 2 edits. When `prefix = true`, also matches terms beginning with the fuzzy prefix. |
| `prefix` | `text`, `str` | `field`, `value` | Every document containing a term starting with `value` (useful for autocomplete and partial identifiers). |
| `regex` | `text`, `str` | `field`, `value` | Terms matching a regular expression pattern (for example `kb_00[1-3]`). |
| `range` | `fast` (`u64`, `i64`, `f64`, `date`) | `field`, any of `gt`, `gte`, `lt`, `lte` | Numeric or RFC 3339 date intervals. Omitting all bounds matches every document that has a value in `field`. |
<!-- mdbooklet:avoid-break-end -->

> **Whole-Word Matching Tip:** `match` searches tokenized whole words (after lowercasing and stemming), so searching `segm` will not match `segments`. Use `prefix` for partial-word autocomplete or `fuzzy` for spelling errors. The Search Workbench even offers a one-click **Find words starting with…** button when a single-word `match` returns zero hits.

## Composing Boolean and Boosted Queries

Switch the **Query Composer** to **Boolean Composer** to combine leaf clauses in three buckets:

- **`must` (AND):** Every clause must match; contributes to BM25 relevance score.
- **`should` (OR / Scoring):** Optional clauses that boost matching documents higher in the ranking (when no `must` clauses exist, at least one `should` clause must match).
- **`must_not` (NOT):** Excludes any matching document without affecting scores.

Each leaf inside a boolean query — or a standalone query wrapped in **Boost Wrapper** (`boost`) — can carry a floating-point `boost` multiplier (for example `boost: 2.5`) to weight title matches above body matches:

```json
{
  "db": "knowledge_base",
  "limit": 10,
  "offset": 0,
  "query": {
    "boolean": {
      "must": [
        { "type": "match", "field": "body", "value": "segments" },
        { "type": "term", "field": "category", "value": "architecture" }
      ],
      "should": [
        { "type": "match", "field": "title", "value": "bm25", "boost": 2.5 }
      ],
      "must_not": [
        { "type": "term", "field": "tags", "value": "deprecated" }
      ]
    }
  }
}
```

## Sorting and Deterministic Pagination (`sort`)

By default, `doc_search` returns hits ordered by descending BM25 relevance score. To sort by a numeric or timestamp column instead, pass `sort: { "field": "<fast_field>", "descending": true }`:

- The target field must be `u64`, `i64`, `f64`, or `date` declared with `fast = true`.
- Documents missing a value in the sort column always appear **last** in both ascending and descending order.
- Equal sort keys maintain a fixed deterministic tie-break order so paging with `limit` and `offset` across an unchanged index never repeats or skips a row.
- When `sort` is applied, `DocSearchResult.sorted` is `true` and each hit's `score` is `0`.

<!-- mdbooklet:page-break -->
