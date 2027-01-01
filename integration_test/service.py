"""The service as it runs on this Hero: its command line, its data over a stop, a restart and a kill, and many callers at the
same time. Everything goes in indexes named test_integration*, which are deleted at the end."""
import http.client, json, os, pathlib, signal, socket, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor

HERO = pathlib.Path.home() / "hero"
BIN = str(pathlib.Path(os.environ.get("PATH_BIN", HERO / "bin")) / "hindex")
SOCKETS = HERO / "var/sockets/local"
SOCKET = SOCKETS / "blood_indexer/rpc_bin.sock"
DB = "test_integration"


def run(*words, code=0):
    r = subprocess.run([BIN, *words], capture_output=True, text=True, timeout=60)
    assert r.returncode == code, f"hindex {' '.join(words)}: code {r.returncode}, not {code}: {r.stdout}{r.stderr}"
    return r.stdout.strip()


class Router(http.client.HTTPConnection):
    def __init__(self):
        super().__init__("x")

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.settimeout(60)
        self.sock.connect(str(SOCKETS / "hero_router/rpc.sock"))

    def call(self, domain, method, **params):
        self.request("POST", f"/local/blood_indexer/api/{domain}/rpc", json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}), {"content-type": "application/json"})
        a = json.loads(self.getresponse().read())
        assert "result" in a, f"{method}: {a}"
        return a["result"]

    def make(self, db=DB):
        f = lambda name, kind, fast=False: {"name": name, "field_type": kind, "stored": True, "indexed": True, "fast": fast, "tokenizer": ""}
        self.call("db", "db_create", req={"db": db, "fields": [f("id", "str"), f("body", "text"), f("n", "i64", True)]})

    def add(self, *docs, db=DB):
        return self.call("docs", "doc_add_batch", req={"db": db, "documents": [doc(*d) for d in docs]})

    def commit(self, db=DB):
        return self.call("docs", "index_commit", db=db)

    def count(self, word=None, field="body", db=DB):
        return self.call("docs", "doc_count", req={"db": db, **({"query": {"leaf": {"type": "term", "field": field, "value": word}}} if word else {})})


def doc(id, body, n=0):
    return {"fields": {"id": id, "body": body, "n": str(n)}, "multi_fields": {}}


def server_pid():
    out = subprocess.run(["pgrep", "-u", str(os.getuid()), "-f", r"(^|/)hindex --server"], capture_output=True, text=True).stdout.split()
    if os.path.isdir("/proc/self/ns"): out = [p for p in out if os.readlink(f"/proc/{p}/ns/pid") == os.readlink("/proc/self/ns/pid")]  # not those in containers
    assert len(out) == 1, f"one server, not {out}"
    return int(out[0])


def until(what, test, seconds=20):
    end = time.time() + seconds
    while time.time() < end:
        try:
            if test():
                return
        except (AssertionError, OSError, http.client.HTTPException, ValueError):
            pass
        time.sleep(0.05)
    raise AssertionError(f"not in {seconds} s: {what}")


def command_line():
    run("--status")
    run("--health")
    run("--nonsense", code=2)
    assert "blood_indexer" in run("--help")
    meta = json.loads(run("--meta"))
    assert "indexer" in json.dumps(meta), meta


def fill():
    r = Router()
    r.make()
    for at in range(0, 3000, 500):
        r.add(*[(f"d{i}", f"every word{i % 10} number{i}", i) for i in range(at, at + 500)])
    assert r.count() == 0, "seen before the commit"
    r.commit()
    whole()


def whole():
    """Is all of [[fill]] there?"""
    r = Router()
    assert r.count("every") >= 3000 and r.count("word3") == 300
    a = r.call("docs", "doc_search", req={"db": DB, "query": {"leaf": {"type": "phrase", "field": "body", "value": "every word7 number2997"}}, "limit": 5})
    assert a["total_hits"] == 1 and a["hits"][0]["doc"]["id"] == "d2997", a
    a = r.call("docs", "doc_search", req={"db": DB, "query": {"leaf": {"type": "term", "field": "body", "value": "word4"}}, "limit": 2, "sort": {"field": "n", "descending": True}})
    assert [h["doc"]["id"] for h in a["hits"]] == ["d2994", "d2984"], a
    return True


def stop_and_start():
    """What was not committed is committed by a stop."""
    r = Router()
    r.add(("stopped", "bystop"))
    assert r.count("bystop") == 0
    run("--restart")
    until("it answers after a restart", whole)
    assert Router().count("bystop") == 1
    run("--stop")
    assert not SOCKET.exists(), "a stopped server left its socket"
    run("--status", code=3)
    run("--start")
    until("it answers after a start", whole)


def killed():
    """What was committed is there after a kill -9 in the middle of writes and commits; nothing is half there."""
    for round in range(3):
        done, stop = [0], threading.Event()

        def write():
            r = Router()
            try:
                for i in range(100000):
                    # Two documents that belong together, in one commit.
                    r.add((f"k{round}_{i}a", f"kill{round}"), (f"k{round}_{i}b", f"kill{round}"))
                    r.commit()
                    done[0] = i + 1
                    if stop.is_set():
                        return
            except (AssertionError, OSError, http.client.HTTPException, ValueError):
                pass

        t = threading.Thread(target=write)
        t.start()
        time.sleep(0.6 + round * 0.13)
        old = server_pid()
        os.kill(old, signal.SIGKILL)
        stop.set()
        t.join()
        until("hero_proc starts it again", lambda: server_pid() != old and whole())
        n = Router().count(f"kill{round}")
        assert done[0] > 3 and n in (2 * done[0], 2 * done[0] + 2), f"{done[0]} commits were answered, and {n} documents are there"
        print(f"    killed after {done[0]} commits", flush=True)


def shut_down():
    old = server_pid()
    r = Router()
    r.add(("shut", "byshutdown"))
    r.call("system", "system_shutdown")
    until("it is back after system_shutdown", lambda: server_pid() != old and whole())
    assert Router().count("byshutdown") == 1


def many():
    """24 callers write, 8 search meanwhile, and an index beside it comes and goes: nothing is lost, no search sees half a commit."""
    r = Router()
    r.make(DB + "_many")
    stop, searches = threading.Event(), [0]

    def write(who):
        r = Router()
        for i in range(40):
            r.add(*[(f"{who}_{i}_{k}", f"many caller{who}") for k in range(5)], db=DB + "_many")
            r.call("docs", "doc_upsert", req={"db": DB + "_many", "field": "id", "value": f"one{who}", "document": doc(f"one{who}", f"upserted turn{i}")})
            if i % 8 == 0:
                r.commit(DB + "_many")

    def look(who):
        r = Router()
        last = 0
        while not stop.is_set():
            n = r.count("many", db=DB + "_many")
            assert n >= last and n % 5 == 0, f"{last} documents, and then {n}"
            last = n
            assert r.count("upserted", db=DB + "_many") <= 24
            searches[0] += 1
            if who == 0:
                r.make(DB + "_side")
                r.add(("x", "y"), db=DB + "_side")
                r.call("db", "db_delete", db=DB + "_side")

    with ThreadPoolExecutor(32) as pool:
        lookers = [pool.submit(look, n) for n in range(8)]
        try:
            list(pool.map(write, range(24)))
        finally:
            stop.set()
        for l in lookers:
            l.result()
    r.commit(DB + "_many")
    assert r.count("many", db=DB + "_many") == 24 * 40 * 5
    assert r.count("upserted", db=DB + "_many") == 24 and r.count("turn39", db=DB + "_many") == 24
    print(f"    {searches[0]} searches meanwhile", flush=True)


def merged():
    """Small segments are merged by the running service, half a minute after their commit; what is found stays, and what is
    deleted meanwhile stays deleted."""
    r = Router()
    folder = HERO / "var/blood_indexer" / DB
    segments = lambda: len(list(folder.glob("*.seg")))
    for i in range(30):
        r.add(*[(f"m{i}_{k}", f"merging part{k}") for k in range(10)])
        r.commit()
    before = segments()
    assert before >= 24, f"only {before} segments to merge"
    gone, end = 0, time.time() + 60
    while segments() > 12 or gone < 9:
        assert time.time() < end, f"still {segments()} segments after 60 s"
        if gone < 9:
            r.call("docs", "doc_delete", req={"db": DB, "field": "body", "value": f"part{gone}"})
            r.commit()
            gone += 1
        n = r.count("merging")
        assert n == 300 - 30 * gone, f"{n} documents after {gone} of 10 parts were deleted"
        time.sleep(3 if gone < 9 else 0.2)
    whole()
    assert r.count("merging") == 30 and r.count("part9") == 30
    print(f"    {before} segments became {segments()}", flush=True)


def main():
    mine = [d["db"] for d in Router().call("db", "db_list") if d["db"].startswith(DB)]
    if mine:
        sys.exit(f"{mine} are there already: of a run that broke off? Look at them, and delete them")
    try:
        for step in (command_line, fill, stop_and_start, killed, shut_down, many, merged):
            t = time.time()
            step()
            print(f"  good: {step.__name__} ({time.time() - t:.1f} s)", flush=True)
    finally:
        def clean():
            r = Router()
            for d in r.call("db", "db_list"):
                if d["db"].startswith(DB):
                    r.call("db", "db_delete", db=d["db"])
            return True
        until("the test indexes are deleted", clean)
    print("all good")


if __name__ == "__main__":
    main()
