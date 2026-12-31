"""The screens (happs2/indexer) on the service that runs here: every page opened on an index with documents, and the main ones
used, with what they did looked up in the service. Everything goes in indexes named test_screens*, which are deleted at the
end. Needs hnav and blood_navigator.

    screens.py [FOLDER]     FOLDER: where pictures go
"""
import os, sys, time
from argparse import Namespace
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, f"{HERE}/../blood_navigator/examples/test")
from screen import happ
from tour_test import Ui, views, visit
from service import Router

HNAV = os.path.expanduser("~/hero/bin/hnav")
HAPP = f"{HERE}/services/hero_indexer/happs2/indexer"
DB = "test_screens"
PICTURES = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else ""


def eventually(what, test, seconds=8):
    end = time.time() + seconds
    while time.time() < end:
        if test(): return
        time.sleep(0.1)
    raise AssertionError(f"not in {seconds} s: {what}")


def button(words): return rf'^(\w+)\s+button "{words}'


def enter(s, field, text):
    s.click(rf'^(\w+)\s+text field "{field}')
    s.ui("ui_key", keys=["ctrl+a"])
    s.ui("ui_type", text=text)


def fill():
    for name in (DB, DB + "_use", DB + "_gone"):
        r = Router()
        r.make(name)
        r.add(*[(f"d{i}", f"a quick word{i % 3} about searching", i) for i in range(40)], db=name)
        r.commit(name)


def search(s): s.wait("40 matches found", find="matches")


def none_found(s): s.wait("0 matches found", find="matches")


def commit(s):
    r = Router()
    r.add(("fromscreen", "waiting"), db=DB + "_use")
    s.click(button("Commit Buffer"))
    eventually("the document is committed", lambda: r.count("waiting", db=DB + "_use") == 1)


def delete(s):
    s.wait(r"\bd1\b", find="d1")
    s.click(button("Delete by Term"))
    enter(s, "e.g. doc_1", "d7")
    s.click(button(r"Delete Matching \(1\)"))
    eventually("the document is gone", lambda: Router().count("d7", "id", db=DB + "_gone") == 0)
    assert Router().count(db=DB + "_gone") == 39


def seed(s):
    s.click(button("Seed"))
    eventually("the sample is there", lambda: any(d["db"] == DB + "_seed" and d["doc_count"] > 0 for d in Router().call("db", "db_list")))


USES = [("search", f"q=quick&field=body&db={DB}", search), ("search", f"q=nowhere&field=body&db={DB}", none_found),
        ("documents", f"db={DB}_gone&filter_field=id", delete), ("maintenance", f"db={DB}_use", commit), ("main", f"seed_db={DB}_seed", seed)]


def use(one):
    page, args, how = one
    try:
        with Ui() as ui: happ(ui, HNAV, HAPP, "test_indexer_" + how.__name__, f"{page}?{args}", lambda s: (how(s), s.picture("used")), PICTURES)
    except Exception as e: return [f"{how.__name__}: {str(e)[:1500]}"]
    return []


def clean():
    r = Router()
    for d in r.call("db", "db_list"):
        if d["db"].startswith(DB): r.call("db", "db_delete", db=d["db"])


def main():
    if PICTURES: os.makedirs(PICTURES, exist_ok=True)
    try:
        fill()
        a = Namespace(hnav=HNAV, pictures=PICTURES)
        with ThreadPoolExecutor(4) as pool:
            seen = list(pool.map(lambda page: visit(HAPP, page, f"db={DB}", a), views(HAPP)))  # first only looking
            faults = [f"{page}: {f}" for _, page, fs in seen for f in fs] + sum(pool.map(use, USES), [])
    finally: clean()
    for f in faults: print(f)
    print(f"{'FAILED' if faults else 'ok'}: {len(seen)} pages opened, {len(USES)} used, {len(faults)} faults")
    return 1 if faults else 0


if __name__ == "__main__": sys.exit(main())
