#!/usr/bin/env python3
"""bowlroll_items.py - the seeder half of a two-stage ArchiveTeam project.

ArchiveTeam projects are two-stage. `bowlroll-grab`'s `pipeline.py` is stage
two: it consumes `file:<id>`/`user:<id>` items a tracker hands it. This is
stage one, which the project is missing without it -- a warrior draining
whatever the tracker holds would stop as soon as the tracker runs dry, and
nothing would ever refill the queue.

Discovery vector: both bowlroll.net file ids (`/file/<id>`) AND user ids
(`/user/<id>`) are bare, sequential integer spaces starting at 1 -- confirmed
by sampling real ids from the site's own public `/api/common-latest-files`
endpoint (both its `id` and `user_id` fields) and from very old ids in each
space (several of the first ~1000 file ids, and the oldest user ids, already
302 to `/errors/404.html`, i.e. deleted/never-existed -- itself useful,
recordable signal, not a dead end). There is no sitemap for either
(bowlroll.net's own `/sitemap.xml` lists five static category pages, not
individual files or users), so this is a flat range to sweep, not something
to crawl -- for either kind.

This seeder's job is therefore just: find the current frontier (the highest
id anyone has used) for whichever kind you ask for, and hand out everything
from wherever the last run left off up to there. New uploads/signups keep
raising the frontier, so a live deployment re-runs this periodically (e.g.
hourly) for BOTH kinds, not once.

WHAT THIS IS NOT: a guarantee that every id in range exists. Deleted
files/users, ids that were never assigned (unlikely, given the evidence so
far, but not something this tool can rule out) and content made permanently
private all still get handed to the tracker -- the grab pipeline is what
discovers and records that outcome, same as it does for a file it can see
but not download.

Examples:
  python3 bowlroll_items.py --kind file --survey
  python3 bowlroll_items.py --kind file --out items.txt --state state.json --limit 5000
  python3 bowlroll_items.py --kind user --out items.txt --state state.json --limit 5000
  python3 bowlroll_items.py --kind file --out items.txt --state state.json --order shuffle --seed 1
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
FRONTIER_FIELD = {"file": "id", "user": "user_id"}


def detect_frontier(kind, log=print, margin=2000):
    """The highest file or user id currently known to exist, from the site's
    own public "latest uploads" feed (its `id` field for files, `user_id` for
    the uploader of each of those files), plus a safety margin: that feed is
    a fixed-size recent-activity window, not a live counter, so the single
    highest id in today's 20 items could already be a little behind the
    literal next-id-to-be-assigned. The margin means a handful of ids past
    the real frontier get checked and found not-to-exist-yet -- cheap, and
    far better than silently missing uploads/signups that landed between two
    runs. (The user-id frontier this derives is necessarily a lower bound --
    it is only ever as fresh as the most recently active uploader among
    today's latest files -- which is fine: the margin already assumes and
    covers exactly this kind of slack.)
    """
    field = FRONTIER_FIELD[kind]
    req = urllib.request.Request(LATEST_API, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    ids = [f[field] for f in data.get("files", []) if field in f]
    if not ids:
        raise RuntimeError("could not determine the current %s frontier: "
                           "%s returned no usable %r field" % (kind, LATEST_API, field))
    frontier = max(ids) + margin
    log("detected %s frontier: max %s seen %d (+%d margin) = %d"
        % (kind, field, max(ids), margin, frontier))
    return frontier


def load_state(path):
    if path and os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            state = json.load(fh)
    else:
        state = {}
    state.setdefault("file_last_id", 0)
    state.setdefault("user_last_id", 0)
    return state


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
    ap.add_argument("--kind", choices=["file", "user"], default="file",
                    help="which id space to seed (default: file)")
    ap.add_argument("--out", help="append <kind>:<id> lines here (one per line)")
    ap.add_argument("--state", help="JSON file tracking the last id seeded "
                    "for EACH kind, so a re-run continues instead of "
                    "starting over (shared across --kind file/user runs)")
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
    state_key = "%s_last_id" % args.kind

    state = load_state(args.state)
    start = args.start if args.start is not None else state[state_key] + 1
    end = args.end if args.end is not None else detect_frontier(args.kind, log)

    if args.survey:
        total = max(0, end - start + 1)
        print("%s range [%d, %d] = %d id(s) not yet seeded"
              % (args.kind, start, end, total))
        return 0

    ids = list(range(start, end + 1))
    if args.order == "shuffle":
        random.Random(args.seed).shuffle(ids)
    ids = ids[:args.limit]

    if not ids:
        log("nothing to seed: %s range [%d, %d] is empty" % (args.kind, start, end))
        return 0

    if args.out:
        with open(args.out, "a", encoding="utf-8") as fh:
            for i in ids:
                fh.write("%s:%d\n" % (args.kind, i))
    else:
        for i in ids:
            print("%s:%d" % (args.kind, i))

    # The high-water mark only advances for INDEX order (a contiguous sweep);
    # shuffled sampling runs are for coverage estimation, not the real seed,
    # so they must not move the resume point and silently skip a range.
    if args.order == "index":
        state[state_key] = max(ids)
        save_state(args.state, state)

    log("seeded %d %s id(s): %s:%d .. %s:%d"
        % (len(ids), args.kind, args.kind, min(ids), args.kind, max(ids)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
