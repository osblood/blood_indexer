# Blood Indexer

**Full-text search for a Hero: put documents in, ask for the best ones.** It is `hero_indexer`, written again in the language Blood, with an engine of its own in place of Tantivy. The program is `hindex`, the service is `blood_indexer`.

> **It has a socket and data of its own**, in `~/hero/var/blood_indexer`, and does not touch the Rust `hero_indexer`. It does not read the files of Tantivy, and starts empty: who owns the documents indexes them again.

## Quick start

Linux, with [blood_lib](https://forge.ourworld.tf/blood_code/blood_lib) next to this checkout.

```bash
make run            # builds, installs ~/hero/bin/hindex, and starts it under hero_proc
hindex --status     # exit code 0: it runs, 3: it does not
hindex --delete     # stops it and takes it out of hero_proc; the data stays
```

Programs call it through `hero_router` as JSON, `/local/blood_indexer/api/<domain>/rpc`, or on `rpc_bin.sock` with a client made from `services/hero_indexer/oschemas`: the contract is that of `hero_indexer`, unchanged.

| Domain | |
|---|---|
| `db` | make, list, look at, close and delete indexes; a sample |
| `docs` | add, replace and delete documents, commit, search, count |
| `system` | health, numbers, shutdown |

A search has a word, all or any words, a phrase (also with a slop), a prefix, a regular expression, a word with one or two letters wrong, a range, and combinations; by score or sorted by a number or a date.

**What is written is found, and safe, after `index_commit`.** A normal stop commits too. A kill or a crash loses what was not committed, as with the Rust one.

## Screens

The program carries the happ `indexer`, six screens. `hnav --app blood_indexer/indexer` opens it from the running program, `hnav --app services/hero_indexer/happs2/indexer` from this folder. Change them in `happs2`; `make screens` copies them to `happs`.

They came from `hero_indexer`. One card is gone: "Storage Footprint" showed how much the lists, documents and columns take, but those were fixed percentages of the total and not measured.

## How it is made

| Library | What |
|---|---|
| `lib/words` | cuts text into words, and the English stemmer |
| `lib/segments` | one segment: an immutable file with some documents and all that is needed to find them |
| `lib/fulltext` | one index: segments, deletes, commits, merging, and the search |
| `lib/indexes` | many indexes by name: at most 64 open, the ones used longest ago close |
| `lib/typed` | numbers, dates and JSON from text, as Rust reads them |
| `server/` | the methods of the contract, and the command line |

The libraries know nothing of the service. Another program needs little more than:

```
let x = fulltext.Index.create(dir, schema, fulltext.Settings {})?
x.add(docs)?
x.commit(now_ms)?
let found = x.search(query, 0, 10, .None)?
```

A segment has a sorted dictionary, lists of documents packed in blocks of 128 with the highest possible score of each block (so a search for the best ten skips most blocks), places for phrases, columns for numbers and dates, and the documents in LZ4. A commit writes a new segment, then a new manifest under another name, and renames it. Each search keeps the segments it began with. Eight or more small neighbours are merged beside the searches, about half a minute after their commit.

### Why not the store `kv` of Blood

Measured with `performance_test/on_kv`: 100,000 documents of 70 words, a commit after each 1,000.

| | `kv` | our segments |
|---|--:|--:|
| on disk, after compacting or merging | 51 MB | 15 MB |
| a word in half of the documents | 0.5 ms | 0.09 ms |
| a word in 30 documents | 0.009 ms | 0.04 ms |

And `kv` did less for it: no scores, and no lengths of documents. It is the better choice only for rare words.

## Tests

| | |
|---|---|
| `make check` | the unit tests, among them searches compared with a slow one that looks at all documents; and lint |
| `make test-compat` | the same calls to the Rust one and ours, each in a container. It needs the Rust program: `lab_rust build . --release --package hero_indexer_server` in `../hero_indexer` |
| `make test-integration` | the installed service: stop, start, kill -9 in the middle of commits, 32 callers at once, merging during deletes |
| `make test-screens` | every page opened, and five used by click and key |
| `make performance` | both in turn, in containers |

The two on the installed service use indexes named `test_*`, which they delete.

In the comparison of 31 December 2026 (10 sets of random documents and questions) no answer differed among 63,181, except those of the next list. Scores are taken as equal within 2 in a million; hits with the same score have no fixed order in Rust, so of those the set is compared.

## What differs from Rust

On purpose:

- **The number of hits of a phrase of three words or more with a slop.** In `doc_count`, `must_not` and a sorted search Rust forgets how far the first words were moved, so it counts more than it finds. The hits of a normal search are the same. Their score, and that of a phrase of two words with a slop, can differ a little, as it does between two runs of the Rust one: it hangs on which word is the rarest in a segment.
- `fuzzy` with `prefix: true` also finds words that begin like that, as the contract says. Rust takes it to mean that two swapped letters are one mistake.
- A range without bounds gives every document with a value. Rust fails.
- To count a question that the search refuses is refused in the same words. In Rust the call breaks.
- A term in a number that is `fast` but not `indexed` is found. Rust counts it, and refuses the search.
- A prefix in a number, date or JSON field: Rust finds some by chance.
- The words for a regular expression that cannot be read are others.
- The number of the first change is 1, not 0.

Not there:

- reading the files of Tantivy, moving data over, and the old method names;
- what Tantivy has but the contract cannot reach: its query language, facets, snippets, other languages than English;
- `fast` on a text, bool, ip, JSON or bytes field is accepted and shown, but does nothing.

## How fast it is

Measured on 31 December 2026 in containers, on the same four processors, in the order Rust, Blood, Blood, Rust: 200,000 documents with a title, 20 to 120 words of text, a tag, a number and a date. No answer was wrong. **Other work ran on the machine (load 6 to 13)**: calls a second moved by a factor of two between rounds, so look at the processor time for each call first.

`×8` is the number of callers.

| Case | CPU µs each: Rust | Blood | | A second: Rust | Blood | p99 ms: Rust | Blood |
|---|--:|--:|--:|--:|--:|--:|--:|
| one frequent word ×8 | 2,363 | 278 | 8.5× | 1,532 | 6,343 | 11.8 | 5.1 |
| one rare word ×8 | 287 | 208 | 1.4× | 9,434 | 10,654 | 2.9 | 3.7 |
| two words, both ×8 | 1,915 | 1,866 | 1.0× | 1,807 | 1,962 | 11.1 | 11.7 |
| three words, any ×8 | 3,224 | 1,098 | 2.9× | 1,140 | 2,836 | 15.9 | 11.0 |
| eight words, any ×8 | 4,705 | 2,180 | 2.2× | 782 | 1,598 | 21.3 | 16.4 |
| phrase of two ×8 | 10,692 | 9,876 | 1.1× | 364 | 389 | 43.0 | 45.0 |
| phrase of two, slop 2 ×8 | 4,547 | 4,143 | 1.1× | 826 | 876 | 34.3 | 32.3 |
| fuzzy, distance 1 ×8 | 6,534 | 2,078 | 3.1× | 582 | 1,776 | 28.4 | 11.1 |
| fuzzy, distance 2 ×8 | 57,407 | 9,334 | 6.2× | 72 | 402 | >100 | 37.8 |
| prefix ×8 | 2,318 | 277 | 8.4× | 1,541 | 8,900 | 13.8 | 4.5 |
| regex ×8 | 218,147 | 13,388 | 16.3× | 21 | 288 | >100 | 59.5 |
| word in a range ×8 | 2,161 | 2,290 | 0.9× | 1,392 | 1,340 | 21.3 | 20.6 |
| word without a word ×8 | 2,435 | 2,254 | 1.1× | 1,296 | 1,365 | 18.1 | 24.5 |
| sorted by a number ×8 | 1,999 | 576 | 3.5× | 1,626 | 3,582 | 18.2 | 10.0 |
| one document by its id ×8 | 136 | 58 | 2.3× | 14,862 | 13,198 | 3.8 | 3.9 |
| count of a word ×8 | 86 | 45 | 1.9× | 15,730 | 14,428 | 3.1 | 3.4 |
| one frequent word, alone ×1 | 2,837 | 371 | 7.7× | 314 | 1,308 | 6.9 | 4.0 |
| add one document ×8 | 68 | 38 | 1.8× | 22,694 | 15,440 | 1.7 | 3.4 |

| | Rust | Blood |
|---|--:|--:|
| adding 200,000 documents, 1,000 in a call | 5.9 s, 9.6 s of processor | 3.1 s, 2.2 s of processor |
| the commit after it | 30 ms | 50 ms |
| memory of its own, after adding | 89 MB | 23 MB |
| the same, after the searches | 225 MB | 42 MB |
| resident, after the searches | 374 MB | 863 MB |
| on disk | 131 MB | 120 MB |
| start until the first answer | 13 ms | 5 ms |
| the program | 15.2 MB | 2.6 MB |

"Resident" is high because each thread that searches maps the files for itself, and Linux counts the same pages of the file each time. They are in memory once, and go when others need the room.

## Licence

Apache License 2.0, copyright 2026 Incubaid NV, Belgium: [LICENSE](LICENSE), [NOTICE](NOTICE). Parts follow Tantivy (MIT) and the stemmer of Snowball (BSD): their licences are in the notice too.
