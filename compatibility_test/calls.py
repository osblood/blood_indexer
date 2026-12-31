"""The calls that both services get."""
import random

DB = "test_a"


def field(name, kind, stored=True, indexed=True, fast=False, tokenizer=""):
    return {"name": name, "field_type": kind, "stored": stored, "indexed": indexed, "fast": fast, "tokenizer": tokenizer}


def doc(multi=None, **fields):
    return {"fields": {k: str(v) for k, v in fields.items()}, "multi_fields": multi or {}}


def leaf(type, field=None, value=None, **more):
    return {"type": type, **({"field": field} if field is not None else {}), **({"value": value} if value is not None else {}), **more}


def search(query=None, db=DB, **more):
    return "docs", "doc_search", {"req": {"db": db, **({"query": query} if query is not None else {}), **more}}


def count(query=None, db=DB):
    return "docs", "doc_count", {"req": {"db": db, **({"query": query} if query is not None else {})}}


def add(d, db=DB):
    return "docs", "doc_add", {"req": {"db": db, "document": d}}


def batch(ds, db=DB):
    return "docs", "doc_add_batch", {"req": {"db": db, "documents": ds}}


def on(domain, method, db=DB):
    return domain, method, {"db": db}


def create(fields, db=DB):
    return "db", "db_create", {"req": {"db": db, "fields": fields}}


def delete(f, v, db=DB):
    return "docs", "doc_delete", {"req": {"db": db, "field": f, "value": v}}


def upsert(f, v, d, db=DB):
    return "docs", "doc_upsert", {"req": {"db": db, "field": f, "value": v, "document": d}}


ALL_KINDS = [field("id", "str"), field("title", "text", fast=True), field("en", "text", tokenizer="en_stem"), field("ws", "text", tokenizer="whitespace"), field("raw", "text", tokenizer="raw"),
             field("u", "u64", fast=True), field("i", "i64", fast=True), field("f", "f64", fast=True), field("slow", "i64"), field("col", "i64", indexed=False, fast=True), field("nothing", "i64", indexed=False),
             field("when", "date", fast=True), field("yes", "bool", fast=True), field("ip", "ip"), field("j", "json"), field("jr", "json", tokenizer="raw"), field("blob", "bytes"),
             field("hidden", "text", stored=False), field("shown", "text", indexed=False), field("tags", "str")]


def names():
    for n in ["", "  ", "--", "!!", "..", "a/b", "a.b", "日本語", "Test A", " test-a ", "é_test_a", "te\"st\n", "x\x0by", "a__b", "_", "TEST_A", "test+a&&b"]:
        for m in ("db_info", "db_schema_get", "db_close", "db_delete"):
            yield on("db", m, n)
        yield create([field("a", "text")], n)
        yield on("db", "db_schema_get", n)
        yield on("db", "db_delete", n)
        yield count(db=n)
    yield on("db", "db_list")


def schemas():
    for f in ([], [field("", "text")], [field("-a", "text")], [field("a", "text"), field("a", "u64")], [field("a", "text", tokenizer="none")], [field("a", "json", tokenizer="none")], [field("a", "str", tokenizer="none")],
              [field("a", "text", indexed=False, tokenizer="none")], [field("a", "text", tokenizer="  ")], [field("a", "text", tokenizer="Raw")], [field("a b\"c", "text", tokenizer="none")], [field("a.b é", "u64")], ALL_KINDS):
        yield create(f, "test_schema")
        yield on("db", "db_schema_get", "test_schema")
        yield add(doc(), "test_schema")
        yield add(doc(a="1"), "test_schema")
        yield on("docs", "index_commit", "test_schema")
        yield search(db="test_schema")
        yield create(f, "test_schema")
        yield on("db", "db_delete", "test_schema")


VALUES = ["", "0", "5", "+5", "-5", " 5", "5 ", "007", "1.5", "1.", ".5", "1e3", "-0", "1e400", "18446744073709551615", "18446744073709551616", "9223372036854775807", "9223372036854775808", "-9223372036854775808",
          "inf", "-Infinity", "NaN", "0.1", "123456789012345678", "1e16", "1e-7", "0.00001", "true", "false", "True", "1.2.3.4", "::1", "::ffff:1.2.3.4", "1.2.3", "01.2.3.4", "fe80::1%eth0",
          "2024-01-02T03:04:05Z", "2024-01-02t03:04:05.123456789z", "2024-01-02 03:04:05+02:30", "2024-02-30T00:00:00Z", "2024-01-02", "1969-12-31T23:59:59.5Z", "2024-01-02T03:04:05",
          "{}", "[]", "{\"b\": 1, \"a\": [1.0, null, true, \"Two Words\", {\"x\": \"2024-01-02T03:04:05Z\"}], \"big\": 1e30, \"q\\\"\": \"\\u00e9\\n\\u0001/\"}", "{\"a\":1,\"a\":2}", "{\"a\":-0,\"b\":18446744073709551615,\"c\":-1.5}", "{bad", "null",
          "Hello World", "héllo wörld", "a\tb\nc\"d\\e\x01"]
KINDS = [f["name"] for f in ALL_KINDS]


def values():
    yield create(ALL_KINDS)
    for name in KINDS:
        for v in VALUES:
            yield add(doc(**{name: v}))
    yield add({"fields": {"nope": "1"}, "multi_fields": {}})
    yield add({"fields": {}, "multi_fields": {"nope": ["1"]}})
    yield add({"fields": {}, "multi_fields": {"u": ["1"]}})
    yield add({"fields": {"title": "last"}, "multi_fields": {"title": ["first", "second"], "tags": ["a", "b", "a"], "id": ["only"], "en": []}})
    yield batch([])
    yield batch([doc(id="b1"), doc(id="b2", u="x"), doc(nope="x")])
    yield batch([doc(id="b1"), doc(id="b2")])
    yield count()
    yield on("docs", "index_commit")
    yield on("docs", "index_commit")
    yield on("docs", "index_reload")
    yield count()
    yield search(limit=1000)
    for name in KINDS:
        for v in VALUES:
            for t in ("term", "match", "phrase", "fuzzy", "prefix"):
                yield count({"leaf": leaf(t, name, v)})
                yield search({"leaf": leaf(t, name, v)}, limit=5)
            yield count({"leaf": leaf("range", name, gte=v)})
            yield count({"leaf": leaf("range", name, gt=v, lte="5")})
            yield count({"leaf": leaf("range", name, gt="-3", lt=v)})
        for down in (True, False):
            yield search({"leaf": leaf("all")}, limit=600, sort={"field": name, "descending": down})
    yield search(sort={"field": "nope"})
    for v in VALUES:
        for name in KINDS:
            yield delete(name, v)
            yield upsert(name, v, doc(**{name: v}))
            yield upsert(name, v, doc(id="other"))
        yield on("docs", "index_commit")
        yield count()
    yield delete("nope", "x")
    yield upsert("nope", "x", doc())
    yield search(limit=1000)
    yield on("db", "db_close")
    yield on("db", "db_close")
    yield count()
    yield on("db", "db_delete")
    yield on("db", "db_delete")
    yield count()


def sample():
    db = "test_sample"
    yield on("db", "db_seed_sample", db)
    yield on("db", "db_seed_sample", db)
    yield on("db", "db_schema_get", db)
    yield create([], db)
    for q in [None, {}, {"leaf": leaf("all")}, {"boolean": {}}, {"boolean": {"must": []}}, {"boost": {"query": leaf("all"), "boost": 3}}, {"boost": {"query": leaf("match", "body", "search"), "boost": 0}}, {"boost": {"query": leaf("match", "body", "search")}},
              {"leaf": leaf("all"), "boolean": {"must": [leaf("match", "body", "search")]}}, {"leaf": leaf("match", "body", "search"), "boolean": {}}]:
        yield search(q, db)
        yield count(q, db)
    for t in ("match", "term", "phrase", "fuzzy", "regex", "prefix", "range"):
        for f in ("title", "body", "id", "", None, "nope"):
            for v in ("search", "Search", "full-text search", "searhc", "sear", "documents can be", "can documents", "hero", "1", "", "  ", "-- !!", "x" * 41, "S.*h", "se(ar)?ch", "d[aeo]c.*", "^search", "search$", "se.*?h", "(", "[", "a{2", "\\bsearch", "(?i)SEARCH", "\\w+", "\\d", ".", ".*", "query|types", "\\p{L}+", "é"):
                yield search({"leaf": leaf(t, f, v)}, db)
    for v in ("full search", "documents individually", "hero is", "is hero indexer", "documents doc_add", "search text full"):
        for slop in (0, 1, 2, 3, 5, 10):
            yield search({"leaf": leaf("phrase", "body", v, slop=slop)}, db)
    for v in ("serach", "searc", "xearch", "documents", "docments", "schma", "ph", "héro"):
        for d in (0, 1, 2, 3, 200):
            for p in (True, False):
                yield search({"leaf": leaf("fuzzy", "body", v, distance=d, prefix=p)}, db)
    for b in (0, 0.5, 1, 2, -1):
        yield search({"leaf": leaf("match", "body", "search documents", boost=b)}, db)
        yield search({"leaf": leaf("match", "body", "search", boost=b)}, db)
        yield search({"boost": {"query": leaf("match", "", "search", boost=2), "boost": b}}, db)
    for limit in (0, 1, 2, 5, 4294967295):
        for offset in (0, 1, 4, 5, 6, 4294967295):
            yield search({"leaf": leaf("match", "", "search")}, db, limit=limit, offset=offset)
            yield search(None, db, limit=limit, offset=offset)
    yield on("db", "db_list")
    yield "system", "ping", {}
    yield on("db", "db_delete", db)


# ---- random

SYLLABLES = ["ba", "do", "ki", "lu", "me", "no", "ra", "sti", "ing", "ed", "tion", "er"]


def random_calls(seed, docs=3000, asks=1500):
    r = random.Random(seed)
    db = f"test_random_{seed}"
    vocabulary = ["".join(r.choice(SYLLABLES) for _ in range(r.randint(1, 4))) for _ in range(400)]
    word = lambda: vocabulary[min(int(r.paretovariate(0.6)) - 1, len(vocabulary) - 1)]
    text = lambda most: " ".join(word() if r.random() > 0.03 else word().capitalize() + r.choice([",", ".", "-x", "'s"]) for _ in range(int(r.paretovariate(1.2) * most / 5) % (most * 3)))
    yield create([field("id", "str"), field("title", "text"), field("body", "text", tokenizer=r.choice(["default", "en_stem", "whitespace"])), field("tag", "str"), field("n", "i64", fast=True), field("p", "f64", fast=True), field("u", "u64"), field("yes", "bool")], db)

    def one(i):
        f = {"id": i, "title": text(5), "body": text(40), "tag": word(), "n": r.randint(-50, 50), "u": r.randint(0, 20), "yes": r.choice(["true", "false"])}
        if r.random() < 0.8:
            f["p"] = round(r.random() * 10, 2)
        if r.random() < 0.1:
            del f["n"]
        return doc({"tag": [word() for _ in range(r.randint(0, 3))]} if r.random() < 0.3 else None, **f)

    def one_leaf():
        t = r.choice(["match"] * 5 + ["term"] * 3 + ["phrase"] * 3 + ["fuzzy", "prefix", "regex", "range", "range", "all"])
        f = r.choice(["title", "body", "body", ""])
        if t == "match":
            return leaf(t, f, " ".join(word() for _ in range(r.choice([1, 1, 2, 3]))), **({"boost": r.choice([0.5, 2, 3])} if r.random() < 0.2 else {}))
        if t == "term":
            f = r.choice(["title", "body", "tag", "yes", "u", "n", "id"])
            return leaf(t, f, {"yes": "true", "u": str(r.randint(0, 22)), "n": str(r.randint(-50, 50)), "id": str(r.randint(0, docs))}.get(f, word()))
        if t == "phrase":
            return leaf(t, f, " ".join(word() for _ in range(r.choice([2, 2, 3]))), slop=r.choice([0, 0, 1, 2, 4]))
        if t == "fuzzy":
            w = list(word())
            w[r.randrange(len(w))] = r.choice("abeikx")
            return leaf(t, f, "".join(w), distance=r.choice([1, 2]))
        if t == "prefix":
            return leaf(t, f, word()[:r.randint(1, 4)])
        if t == "regex":
            return leaf(t, f, r.choice(["{}.*", ".*{}", "[bd]{}", "({}|no)+", "{}(ing|ed)?"]).format(word()[:3]))
        if t == "range":
            f = r.choice(["n", "p", "u"])
            a, b = sorted((r.randint(0 if f != "n" else -50, 40), r.randint(0, 50)))
            return leaf(t, f, **{r.choice(["gt", "gte"]): str(a)}, **({r.choice(["lt", "lte"]): str(b)} if r.random() < 0.7 else {}))
        return leaf("all")

    def query():
        k = r.random()
        if k < 0.35:
            return {"leaf": one_leaf()}
        if k < 0.42:
            return {"boost": {"query": one_leaf(), "boost": r.choice([0.3, 2.5])}}
        part = lambda most: [one_leaf() for _ in range(r.randint(0, most))]
        return {"boolean": {"must": part(2), "should": part(4), "must_not": part(1)}}

    def ask():
        q = query()
        more = {"limit": r.choice([1, 5, 10, 50]), "offset": r.choice([0, 0, 0, 3, 20])}
        if r.random() < 0.1:
            more["sort"] = {"field": r.choice(["n", "p"]), "descending": r.random() < 0.5}
        yield search(q, db, **more)
        yield count(q, db)

    n = 0
    for part in range(3):
        while n < docs * (part + 1) // 3:
            yield batch([one(i) for i in range(n, n + 200)], db)
            n += 200
        yield on("docs", "index_commit", db)
        for _ in range(asks // 3):
            yield from ask()
        if part == 1:  # From here on the scores of Rust depend on what it has merged: see compare.py.
            for _ in range(200):
                i = r.randrange(n)
                yield (delete("id", str(i), db) if r.random() < 0.5 else upsert("id", str(i), one(i), db))
            yield delete("tag", vocabulary[3], db)
            yield on("docs", "index_commit", db)
            for _ in range(asks // 3):
                yield from ask()
    yield on("db", "db_close", db)
    for _ in range(50):
        yield from ask()
    yield on("db", "db_delete", db)


def all_calls(seeds):
    yield from names()
    yield from schemas()
    yield from values()
    yield from sample()
    for s in seeds:
        yield from random_calls(s)
