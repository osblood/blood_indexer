"""A container with a small Hero in it: hero_router and one of the two indexers."""
import os, pathlib, subprocess

REPO = pathlib.Path(__file__).resolve().parent.parent
BIN = pathlib.Path(os.environ.get("PATH_BIN", pathlib.Path.home() / "hero/bin"))
# Built with: lab_rust build . --release --package hero_indexer_server, in the repo hero_indexer.
RUST = pathlib.Path(os.environ.get("RUST_HERO_INDEXER", pathlib.Path.home() / "hero/build/target/linux-x86_64/release/hero_indexer"))
IMAGE = "localhost/test_blood_proxy_python:1"
SERVERS = {"rust": ("hero_indexer", "hero_indexer --server", "index"), "blood": ("blood_indexer", "hindex --server", "blood_indexer")}


class Box:
    def __init__(self, who, name, extra=(), memory="8g"):
        self.who, self.name = who, f"test_blood_indexer_{name}_{who}"
        self.service, self.server, data = SERVERS[who]
        self.sockets, self.data = "/root/hero/var/sockets/local", f"/root/hero/var/{data}"
        self.folder = REPO / "target" / name / who
        subprocess.run(["podman", "rm", "-f", "-t", "0", self.name], capture_output=True)
        self.folder.mkdir(parents=True, exist_ok=True)
        for f in [BIN / "hero_router", RUST if who == "rust" else REPO / "target/hindex", *extra]:
            subprocess.run(["cp", str(f), str(self.folder / f.name)], check=True)
        subprocess.run(["podman", "run", "-d", "--rm", "--init", "--name", self.name, "--network", "none", "--memory", memory, "-v", f"{self.folder}:/opt/box:ro",
                        "--entrypoint", "sleep", IMAGE, "3600"], check=True, capture_output=True)

    def sh(self, script, ok=True, timeout=120):
        r = subprocess.run(["podman", "exec", self.name, "taskset", "-c", "8-15", "bash", "-c", "export HOME=/root PATH=/opt/box:$PATH; cd; " + script], capture_output=True, text=True, timeout=timeout)
        if ok and r.returncode:
            raise SystemExit(f"{self.who}: {script[:300]}\n{r.stdout[-2000:]}{r.stderr[-2000:]}")
        return r.stdout

    def start(self):
        self.sh(f"setsid hero_router --server > router.log 2>&1 < /dev/null & for i in $(seq 200); do test -S {self.sockets}/hero_router/rpc.sock && exit 0; sleep 0.05; done; cat ~/router.log; exit 1")
        self.start_server()

    def start_server(self):
        self.sh(f"rm -f {self.sockets}/{self.service}/rpc_bin.sock; setsid {self.server} >> server.log 2>&1 < /dev/null & for i in $(seq 2000); do test -S {self.sockets}/{self.service}/rpc_bin.sock && exit 0; sleep 0.005; done; cat ~/server.log; exit 1")
        self.pid = self.sh(f"pgrep -o -f '^{self.server}'").strip()

    def end(self):
        subprocess.run(["podman", "rm", "-f", "-t", "0", self.name], capture_output=True)
