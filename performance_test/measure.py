#!/usr/bin/env python3
"""hero_indexer (Rust) beside blood_indexer: each in a container with hero_router, pinned to the same processors, the same
documents and the same calls, measured one after the other in the order Rust, Blood, Blood, Rust. Writes
target/performance.json.   measure.py [DOCUMENTS] [rust|blood] [only=TEXT]   rust, blood: leave that one out. only: cases with this text"""
import json, os, statistics, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "compatibility_test"))
from box import Box, REPO, RUST

SERVER, FRONT, LOAD = "8-11", "12,13", "14,15"
SECONDS = 1
DOCS = int(sys.argv[1]) if len(sys.argv) > 1 else 200_000
ONLY = next((a[5:] for a in sys.argv if a.startswith("only=")), "")
leaf = lambda type, field, value=None, **more: {"type": type, "field": field, **({"value": value} if value else {}), **more}
S = lambda query, **more: ("doc_search", {"query": query, "limit": 10, **more})
# name, (method, request), connections. w0000x is a frequent word, w4xxxx a rare one.
CASES = [
    ("one frequent word", S({"leaf": leaf("match", "body", "w0000@")}), 8),
    ("one rare word", S({"leaf": leaf("match", "body", "w2@@@@")}), 8),
    ("two words, both", S({"leaf": leaf("match", "body", "w0000@ w000@@")}), 8),
    ("three words, any", S({"boolean": {"should": [leaf("match", "body", w) for w in ("w0000@", "w000@@", "w00@@@")]}}), 8),
    ("eight words, any", S({"boolean": {"should": [leaf("match", "body", w) for w in ("w0000@", "w0000@", "w000@@", "w000@@", "w00@@@", "w00@@@", "w0@@@@", "w0@@@@")]}}), 8),
    ("phrase of two", S({"leaf": leaf("phrase", "body", "w0000@ w0000@")}), 8),
    ("phrase of two, slop 2", S({"leaf": leaf("phrase", "body", "w0000@ w000@@", slop=2)}), 8),
    ("fuzzy, distance 1", S({"leaf": leaf("fuzzy", "body", "w1@@@@")}), 8),
    ("fuzzy, distance 2", S({"leaf": leaf("fuzzy", "body", "w1@@@@", distance=2)}), 8),
    ("prefix", S({"leaf": leaf("prefix", "body", "w3@@")}), 8),
    ("regex", S({"leaf": leaf("regex", "body", "w.*@@@")}), 8),
    ("word in a range", S({"boolean": {"must": [leaf("match", "body", "w000@@"), leaf("range", "n", gte="2@@@@", lt="4@@@@")]}}), 8),
    ("word without a word", S({"boolean": {"must": [leaf("match", "body", "w000@@")], "must_not": [leaf("match", "body", "w0000@")]}}), 8),
    ("sorted by a number", S({"leaf": leaf("match", "body", "w000@@")}, sort={"field": "n", "descending": True}), 8),
    ("one document by its id", S({"leaf": leaf("term", "id", "doc0@@@@@")}), 8),
    ("count of a word", ("doc_count", {"query": {"leaf": leaf("match", "body", "w000@@")}}), 8),
    ("one frequent word, alone", S({"leaf": leaf("match", "body", "w0000@")}), 1),
    ("add one document", ("doc_add", {"document": {"fields": {"id": "new@@@@@@", "title": "w0@@@@ w00@@@", "body": " ".join(["w0@@@@"] * 40), "n": "@@@"}, "multi_fields": {}}}), 8),
]


class Run(Box):
    def __init__(self, who):
        (REPO / "target/performance").mkdir(parents=True, exist_ok=True)
        super().__init__(who, "performance", [REPO / "target/performance/load", HERE / "worker.py"])
        self.out = {}

    def start_server(self):
        super().start_server()
        self.sh(f"taskset -apc {SERVER} {self.pid} >/dev/null; for p in $(pgrep -f 'hero_router --server'); do taskset -apc {FRONT} $p > /dev/null; done")

    def ticks(self):
        f = self.sh(f"cat /proc/{self.pid}/stat").rsplit(")", 1)[1].split()
        return (int(f[11]) + int(f[12])) * 10

    def memory(self):
        s = self.sh(f"cat /proc/{self.pid}/smaps_rollup")
        kb = lambda k: int(s.split(k + ":", 1)[1].split()[0])
        return {"own_mb": round(kb("Private_Dirty") / 1024, 1), "resident_mb": round(kb("Rss") / 1024, 1)}

    def disk(self):
        return {"mb": round(int(self.sh(f"du -sk --apparent-size {self.data}/test_perf | cut -f1")) / 1024, 1), "files": int(self.sh(f"ls {self.data}/test_perf | wc -l"))}

    def ready(self):
        self.start()
        self.out["memory, empty"] = self.memory()
        before = self.ticks()
        self.out["fill"] = json.loads(self.sh(f"taskset -c {LOAD} python3 /opt/box/worker.py {self.service} {DOCS}", timeout=900))
        self.out["fill"]["cpu_s"] = (self.ticks() - before) / 1000
        self.out["peak_mb"] = round(int(self.sh(f"grep VmHWM /proc/{self.pid}/status").split()[1]) / 1024, 1)
        self.out["memory, filled"] = self.memory()
        self.out["disk"] = self.disk()

    def cases(self):
        out = {}
        for name, (method, req), conns in CASES:
            if ONLY not in name:
                continue
            body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": {"req": {"db": "test_perf", **req}}})
            out[f"{name} ×{conns}"] = self.load(f"{self.sockets}/hero_router/rpc.sock http /local/{self.service}/api/docs/rpc '{body}' {conns} {SECONDS}")
        return out

    def load(self, args):
        ticks = f"sed 's/.*) //' /proc/{self.pid}/stat | cut -d' ' -f12,13"
        a, line, b = self.sh(f"{ticks}; taskset -c {LOAD} load {args} 2> load.err; {ticks}").strip().split("\n")
        r = json.loads(line)
        r["cpu_us"] = (sum(map(int, b.split())) - sum(map(int, a.split()))) * 10 * 1000 / max(1, (r["good"] + r["wrong"]) * (SECONDS + 0.2) / SECONDS)
        if r["wrong"] or r["broken"]:
            r["sample"] = self.sh("cat load.err")[:300]
        return r

    def again(self):
        """How long a start takes with this data, until the first answer. Then the size on the disk when it has merged."""
        self.sh(f"pkill -TERM -o -f '^{self.server}'; while kill -0 {self.pid} 2>/dev/null; do sleep 0.02; done")
        ask = f"curl -s --unix-socket {self.sockets}/hero_router/rpc.sock http://x/local/{self.service}/api/docs/rpc -H 'content-type: application/json' -d '" + json.dumps({"jsonrpc": "2.0", "id": 1, "method": "doc_count", "params": {"req": {"db": "test_perf"}}}) + "'"
        self.out["start_ms"] = int(self.sh(f"taskset -c {SERVER} setsid {self.server} > server2.log 2>&1 < /dev/null & T=$(date +%s%N); until {ask} | grep -q '\"result\":[0-9]'; do sleep 0.005; done; echo $(( ($(date +%s%N) - T) / 1000000 ))"))
        self.out["disk, at the end"] = self.disk()


def main():
    (REPO / "target/performance").mkdir(parents=True, exist_ok=True)
    subprocess.run(["cc", "-O2", "-pthread", str(HERE / "load.c"), "-o", str(REPO / "target/performance/load")], check=True)
    began = os.getloadavg()[0]
    who = [w for w in ("rust", "blood") if w not in sys.argv]
    boxes = {w: Run(w) for w in who}
    out = {"documents": DOCS, "cases": {}, "other": {}, "program_mb": {"rust": round(RUST.stat().st_size / 1e6, 1), "blood": round((REPO / "target/hindex").stat().st_size / 1e6, 1)}}
    try:
        for b in boxes.values():  # not together: they have the same processors
            b.ready()
            print(b.who, json.dumps(b.out), flush=True)
        for w in who + who[::-1]:
            t = time.time()
            for name, r in boxes[w].cases().items():
                out["cases"].setdefault(name, {}).setdefault(w, []).append(r)
            print(w, "measured", round(time.time() - t), "s", flush=True)
        for b in boxes.values():
            b.out["memory, after the load"] = b.memory()
            b.again()
            out["other"][b.who] = b.out
    finally:
        for b in boxes.values():
            b.end()
    out["load_of_the_machine"] = [round(began, 1), round(os.getloadavg()[0], 1)]
    (REPO / "target/performance.json").write_text(json.dumps(out, indent=1))
    middle = lambda rows, k: statistics.median(r[k] for r in rows)
    print("| Case | a second: Rust | Blood | | CPU µs: Rust | Blood | p50 ms: Rust | Blood | p99 ms: Rust | Blood |\n|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|")
    for name, by in out["cases"].items():
        n = {w: middle(by[w], "per_second") for w in boxes}
        cells = [f"{n[w]:,.0f}" for w in boxes] + [f"{n[who[-1]] / max(n[who[0]], 1):.1f}×"] + [f"{middle(by[w], 'cpu_us'):.0f}" for w in boxes]
        cells += [f"{middle(by[w], k) / 1000:.2f}" for k in ("p50_us", "p99_us") for w in boxes]
        print(f"| {name} | " + " | ".join(cells) + " |")
        for w in boxes:
            for r in by[w]:
                if r["wrong"] or r["broken"]:
                    print("    WRONG", w, r["wrong"], r["broken"], r.get("sample", ""))
    print(json.dumps(out["other"], indent=1), out["program_mb"], out["load_of_the_machine"])


if __name__ == "__main__":
    main()
