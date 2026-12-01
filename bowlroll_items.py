#!/usr/bin/env python3
"""bowlroll_items.py - the seeder half of a two-stage ArchiveTeam project.

ArchiveTeam projects are two-stage. `bowlroll-grab`'s `pipeline.py` is stage
two: it consumes `file:<id>` items a tracker hands it. This is stage one,
which the project is missing without this repo -- a warrior draining
whatever the tracker holds would stop as soon as the tracker runs dry, and
nothing would ever refill the queue.

Discovery vector: bowlroll.net file ids are a single, bare, sequential
integer space -- `/file/<id>` -- confirmed by sampling real ids from the
site's own public `/api/common-latest-files` endpoint (recent uploads) and
from very old ids (several of the first ~1000 already 302 to
`/errors/404.html`, i.e. deleted/never-existed, which is itself useful
signal, not a dead end: a deleted id is still worth recording as "checked,
gone" exactly once). There is no file-level sitemap (bowlroll.net's own
`/sitemap.xml` lists five static category pages, not individual files), so
unlike da-archiver's sitemap walk, this is a flat integer range, not
something to crawl.

This seeder's job is therefore just: find the current frontier (the highest
id anyone has uploaded), and hand out everything from wherever the last run
left off up to there. New uploads keep raising the frontier, so a live
deployment re-runs this periodically (e.g. hourly) rather than once.

WHAT THIS IS NOT: a guarantee that every id in range exists. Deleted
deviations, ids that were never assigned (unlikely, given the evidence so
far, but not something this tool can rule out) and ids made permanently
private all still get handed to the tracker -- the grab pipeline is what
discovers and records that outcome, same as it does for a file it can see
but not download.

Examples:
  python3 bowlroll_items.py --survey
  python3 bowlroll_items.py --out items.txt --state state.json --limit 5000
  python3 bowlroll_items.py --out items.txt --state state.json --order shuffle --seed 1
"""
from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
import urllib.error
import urllib.request

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")
LATEST_API = "https://bowlroll.net/api/common-latest-files"


def detect_frontier(log=print, margin=2000):
    """The highest file id currently known to exist, from the site's own
    public "latest uploads" feed, plus a safety margin: that feed is a
    fixed-size recent-activity window, not a live counter, so the single
    highest id in today's 20 items could already be a little behind the
    literal next-id-to-be-assigned. The margin means a handful of ids past
    the real frontier get checked and found not-to-exist-yet -- cheap, and
    far better than silently missing uploads that landed between two runs.
    """
    req = urllib.request.Request(LATEST_API, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    ids = [f["id"] for f in data.get("files", []) if "id" in f]
    if not ids:
        raise RuntimeError("could not determine the current frontier: "
                           "%s returned no file ids" % LATEST_API)
    frontier = max(ids) + margin
    log("detected frontier: max id seen %d (+%d margin) = %d"
        % (max(ids), margin, frontier))
    return frontier


def load_state(path):
    if path and os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    return {"last_id": 0}


def save_state(path, state):
    if not path:
        return
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(state, fh)
    os.replace(tmp, path)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", help="append file:<id> lines here (one per line)")
    ap.add_argument("--state", help="JSON file tracking the last id seeded, "
                    "so a re-run continues instead of starting over")
    ap.add_argument("--start", type=int, help="first id (default: resume "
                    "from --state, or 1)")
    ap.add_argument("--end", type=int, help="last id, inclusive (default: "
                    "auto-detect the current frontier)")
    ap.add_argument("--limit", type=int, default=10000,
                    help="stop after this many ids (default: 10000)")
    ap.add_argument("--order", choices=["index", "shuffle"], default="index")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--survey", action="store_true",
                    help="just report the detected range, write nothing")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args(argv)

    log = (lambda *a: None) if args.quiet else (lambda m: print(m, file=sys.stderr))

    state = load_state(args.state)
    start = args.start if args.start is not None else state["last_id"] + 1
    end = args.end if args.end is not None else detect_frontier(log)

    if args.survey:
        total = max(0, end - start + 1)
        print("range [%d, %d] = %d id(s) not yet seeded" % (start, end, total))
        return 0

    ids = list(range(start, end + 1))
    if args.order == "shuffle":
        random.Random(args.seed).shuffle(ids)
    ids = ids[:args.limit]

    if not ids:
        log("nothing to seed: range [%d, %d] is empty" % (start, end))
        return 0

    if args.out:
        with open(args.out, "a", encoding="utf-8") as fh:
            for i in ids:
                fh.write("file:%d\n" % i)
    else:
        for i in ids:
            print("file:%d" % i)

    # The high-water mark only advances for INDEX order (a contiguous sweep);
    # shuffled sampling runs are for coverage estimation, not the real seed,
    # so they must not move the resume point and silently skip a range.
    if args.order == "index":
        state["last_id"] = max(ids)
        save_state(args.state, state)

    log("seeded %d id(s): file:%d .. file:%d" % (len(ids), min(ids), max(ids)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
