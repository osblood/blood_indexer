"""Runs in a container: sends the calls of calls.json to hero_router, and prints the answers as JSON lines.
Usage: driver.py SERVICE FOLDER"""
import http.client, json, os, socket, sys

service, folder = sys.argv[1:3]


class Unix(http.client.HTTPConnection):
    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.settimeout(60)
        self.sock.connect(os.path.expanduser("~/hero/var/sockets/local/hero_router/rpc.sock"))


line = Unix("x")
for domain, method, params in json.load(open(f"{folder}/calls.json")):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
    line.request("POST", f"/local/{service}/api/{domain}/rpc", body, {"content-type": "application/json"})
    answer = json.loads(line.getresponse().read())
    print(json.dumps(answer["result"] if "result" in answer else {"error": [answer["error"]["code"], answer["error"]["message"]]}))
