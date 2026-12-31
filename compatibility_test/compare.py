#!/usr/bin/env python3
"""The same calls to hero_indexer (Rust) and blood_indexer, each in a container with a small Hero of its own, as JSON through
hero_router. Prints where the answers differ, and which differences we chose.
    compare.py [--seeds N] [--all] [--itself]     --all: also the differences that we chose. --itself: Rust with Rust, to see what
                                                  is chance there

Hits with the same score have no fixed order in Rust: it spreads documents over its segments by chance. So of those the
set is compared, and where a page ends in the middle of them only their number."""
import json, re, sys
from concurrent.futures import ThreadPoolExecutor

import calls
from box import Box, REPO

HERE = REPO / "compatibility_test"
WORK = REPO / "target/compatibility"
# Different on purpose: a pattern of the call and its difference, and why. See the README.
CHOSEN = json.load(open(HERE / "chosen.json"))
NEAR = 2e-6  # of the score: the sum of f32 in another order


def near(a, b):
    return abs(a - b) <= NEAR * max(1, abs(a), abs(b))


def key(h):
    return json.dumps([h["doc"], h.get("multi_doc")], sort_keys=True)


def hits(a, b, page_full, sort):
    if len(a) != len(b):
        return [f"{len(a)} hits | {len(b)}"]
    for i, (x, y) in enumerate(zip(a, b)):
        if not near(x["score"], y["score"]):
            return [f"score {i}: {x['score']} | {y['score']}   {x['doc'].get('id')} | {y['doc'].get('id')}"]
    # Dates are sorted by whole seconds.
    value = lambda h: h["doc"].get(sort["field"], "none").split(".")[0].split("+")[0].strip("Z ") if sort and sort["field"] == "when" else h["doc"].get(sort["field"], "none") if sort else round(h["score"], 4)
    if sort and [value(h) for h in a] != [value(h) for h in b]:
        return ["another order by the field"]
    # In groups of the same score; the first and the last group can be cut by the page.
    i = 0
    while i < len(a):
        j = i + 1
        while j < len(a) and (value(a[j]) == value(a[i]) if sort else near(a[j]["score"], a[j - 1]["score"])):
            j += 1
        if i > 0 and (j < len(a) or not page_full) and sorted(map(key, a[i:j])) != sorted(map(key, b[i:j])):
            return [f"other hits {i} to {j}: {[h['doc'].get('id') for h in a[i:j]][:5]} | {[h['doc'].get('id') for h in b[i:j]][:5]}"]
        i = j
    return []


def loose_phrase(q, words=3):
    """Has it a phrase of three words or more that may be moved? Those Rust counts wider than it finds them."""
    leaves = [q.get("leaf"), (q.get("boost") or {}).get("query"), *(l for part in (q.get("boolean") or {}).values() for l in part or [])]
    return [l for l in leaves if l and l["type"] == "phrase" and l.get("slop") and len(l["value"].split()) >= words]


def difference(method, params, a, b):
    if method in ("doc_search", "doc_count") and (loose := loose_phrase(params["req"].get("query") or {})) and "error" not in str(a) + str(b):
        if a == b or method == "doc_count" or a["total_hits"] == b["total_hits"] and not hits(a["hits"], b["hits"], True, params["req"].get("sort")):
            return [] if a == b or method == "doc_search" else ["LOOSE PHRASE"]
        out = any(l in ((params["req"]["query"].get("boolean") or {}).get("must_not") or []) for l in loose)
        differ = hits(a["hits"], b["hits"], True, None)
        # The score of such a phrase hangs on which of its words is looked at first, the rarest of the segment: --itself.
        if differ and differ[0].startswith("score") and len(a["hits"]) == len(b["hits"]):
            return ["LOOSE SCORE"]
        # What is found is the same, but where the phrase says what is left out: there Rust does not look at the score.
        return ["LOOSE PHRASE"] if out or params["req"].get("sort") or not hits(a["hits"], b["hits"], True, params["req"].get("sort")) else ["loose phrase"] + hits(a["hits"], b["hits"], True, None)
    if isinstance(a, dict) and isinstance(b, dict) and "hits" in a and "hits" in b:
        out = [] if a["total_hits"] == b["total_hits"] else [f"total {a['total_hits']} | {b['total_hits']}"]
        if a.get("sorted") != b.get("sorted"):
            out.append(f"sorted {a.get('sorted')} | {b.get('sorted')}")
        req = params["req"]
        full = len(a["hits"]) + (req.get("offset") or 0) < a["total_hits"]
        if req.get("limit") == 1000 and not out:  # All documents: every one is compared.
            x, y = sorted(map(key, a["hits"])), sorted(map(key, b["hits"]))
            return out + [f"doc {p} | {q}" for p, q in zip(x, y) if p != q][:3]
        differ = hits(a["hits"], b["hits"], full, req.get("sort"))
        # Two words that may be moved: the same documents, but a score that hangs on the rarest word of the segment, also
        # between two runs of Rust: --itself.
        if not out and differ and differ[0].startswith("score") and loose_phrase(req.get("query") or {}, 2):
            return ["LOOSE SCORE"]
        return out + differ
    if method in ("db_create", "db_info", "db_list", "db_seed_sample") and "error" not in str(a)[:10]:
        bare = lambda x: [bare(i) for i in x] if isinstance(x, list) else {k: v for k, v in x.items() if k != "size_bytes"} if isinstance(x, dict) else x
        a, b = bare(a), bare(b)
    if method == "ping" or method in ("doc_add", "doc_upsert", "doc_add_batch", "index_commit") and "error" not in str(a) + str(b):
        # The numbers of changes: Rust counts its own way after a commit and a start.
        zero = lambda x: x["count"] if isinstance(x, dict) and "count" in x else x != 0 if method == "index_commit" else "a number"
        a, b = zero(a), zero(b)
    return [] if a == b else [f"{json.dumps(a)[:260]} | {json.dumps(b)[:260]}"]


def main():
    seeds = int(sys.argv[sys.argv.index("--seeds") + 1]) if "--seeds" in sys.argv else 4
    WORK.mkdir(parents=True, exist_ok=True)
    asked = list(calls.all_calls(range(1, seeds + 1)))

    def one(who, name="compatibility"):
        b = Box(who, name, [HERE / "driver.py"])
        try:
            (b.folder / "calls.json").write_text(json.dumps(asked))
            b.start()
            lines = b.sh(f"python3 /opt/box/driver.py {b.service} /opt/box 2>&1 || tail -5 server.log", timeout=900).splitlines()
            (WORK / f"{who}.jsonl").write_text("\n".join(lines))
            (WORK / f"{who}.log").write_text(b.sh("cat server.log"))
            return [json.loads(x) for x in lines if x[:1] in '{["tf0123456789']
        finally:
            b.end()

    with ThreadPoolExecutor(2) as pool:
        rust, blood = pool.map(one, ("rust", "rust"), ("compatibility", "itself")) if "--itself" in sys.argv else pool.map(one, ("rust", "blood"))
    if len(rust) != len(asked) or len(blood) != len(asked):
        print(f"{len(asked)} calls, but rust answered {len(rust)} and blood {len(blood)}")
    wrong, chosen, kinds = 0, {}, {}
    for (domain, method, params), a, b in zip(asked, rust, blood):
        diff = difference(method, params, a, b)
        if not diff:
            continue
        text = f"{method} {json.dumps(params, ensure_ascii=False)} => {' '.join(diff)}"
        why = next((why for word, why in CHOSEN if re.search(word, text)), None)
        if why:
            chosen[why] = chosen.get(why, 0) + 1
            if "--all" in sys.argv:
                print("chosen", text[:600])
            continue
        wrong += 1
        if wrong <= 80:
            print(text[:700])
    print(f"{len(asked)} answers compared: {wrong} differ, and {sum(chosen.values())} by choice")
    for why, n in chosen.items():
        print(f"  {n:4} {why}")
    sys.exit(1 if wrong or len(blood) != len(asked) else 0)


if __name__ == "__main__":
    main()
