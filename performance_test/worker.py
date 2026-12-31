"""Runs in a container, next to the service: makes the index. worker.py SERVICE DOCUMENTS"""
import http.client, json, os, random, socket, sys, time

service, DOCS = sys.argv[1], int(sys.argv[2])
WORDS = 50_000


class Unix(http.client.HTTPConnection):
    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.settimeout(300)
        self.sock.connect(os.path.expanduser("~/hero/var/sockets/local/hero_router/rpc.sock"))


line = Unix("x")


def body(domain, method, params):
    return f"/local/{service}/api/{domain}/rpc", json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()


def send(at, data):
    line.request("POST", at, data, {"content-type": "application/json"})
    a = json.loads(line.getresponse().read())
    if "result" not in a:
        sys.exit(f"{a}")
    return a["result"]


# Words as often as in a language: number n about 1/n of the time. Their number is their name, so that the load can choose
# frequent and rare ones.
r = random.Random(5)
weights = [1 / (n + 3) for n in range(WORDS)]
total = 0
cumulative = [total := total + w for w in weights]
words = r.choices([f"w{n:05}" for n in range(WORDS)], cum_weights=cumulative, k=2_000_000)


def some(n):
    at = r.randrange(len(words) - n)
    return " ".join(words[at:at + n])


def document(i):
    return {"fields": {"id": f"doc{i:06}", "title": some(r.randint(3, 9)), "body": some(r.randint(20, 120)), "tag": f"t{i % 100:02}", "n": str(r.randint(0, 99999)), "when": f"20{i % 25:02}-0{i % 9 + 1}-1{i % 10}T10:00:00Z"}, "multi_fields": {}}


f = lambda name, kind, fast=False: {"name": name, "field_type": kind, "stored": True, "indexed": True, "fast": fast, "tokenizer": ""}
send(*body("db", "db_create", {"req": {"db": "test_perf", "fields": [f("id", "str"), f("title", "text"), f("body", "text"), f("tag", "str"), f("n", "i64", True), f("when", "date", True)]}}))
adding = 0
for at in range(0, DOCS, 1000):
    b = body("docs", "doc_add_batch", {"req": {"db": "test_perf", "documents": [document(i) for i in range(at, min(at + 1000, DOCS))]}})
    t = time.time()
    send(*b)
    adding += time.time() - t
t = time.time()
send(*body("docs", "index_commit", {"db": "test_perf"}))
print(json.dumps({"add_s": round(adding, 2), "commit_s": round(time.time() - t, 2)}))
