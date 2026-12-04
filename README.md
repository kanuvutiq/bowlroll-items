# bowlroll-items

The seeder half of a two-stage ArchiveTeam-style project for
[bowlroll.net](https://bowlroll.net/). [`bowlroll-grab`](https://github.com/snavorious/bowlroll-grab)'s
`pipeline.py` is stage two: it consumes `file:<id>`/`user:<id>` items a
tracker hands it. This is stage one, which the project would otherwise be
missing -- a warrior draining whatever the tracker holds would stop as soon
as it ran dry, with nothing to refill the queue.

## Discovery vector

Both bowlroll.net file ids (`/file/<id>`) and user ids (`/user/<id>`) are
bare, sequential integer spaces starting at 1 -- confirmed by sampling real
ids from the site's own public `/api/common-latest-files` endpoint (both its
`id` and `user_id` fields) and from the oldest ids in each space (several of
the first ~1000 file ids, and the oldest user ids, already 302 to
`/errors/404.html`, i.e. deleted/never-existed, which is itself useful,
recordable signal, not a dead end). There is no sitemap for either --
`bowlroll.net/sitemap.xml` lists five static category pages, not individual
files or users -- so unlike a sitemap-walking seeder, this is a flat range to
sweep, not something to crawl, for either kind.

```
python3 bowlroll_items.py --kind file --survey
python3 bowlroll_items.py --kind file --out items.txt --state state.json --limit 5000
python3 bowlroll_items.py --kind user --out items.txt --state state.json --limit 5000
```

`--state` tracks the last id seeded **for each kind independently** (`file:`
and `user:` runs share one state file but never disturb each other's resume
point), so re-running the same command continues a sweep instead of
restarting it; `--end` auto-detects the current frontier (the highest real
upload/signup id, plus a safety margin for activity that lands between runs)
when not given explicitly.

**What this is not**: a guarantee every id in range exists or is reachable --
deleted files/users, and (per `bowlroll-grab`'s README) files gated behind a
login this project doesn't have, are both expected, normal outcomes that the
grab pipeline discovers and records, not failures of this seeder.

## Scale

A live 40-id uniform-random density sample for each kind, existence
checked via the real 404 redirect:

| kind | range sampled | density | estimate |
|---|---:|---:|---:|
| file | [1, 364,210] | 88.7% ever existed (46.3% deleted by uploader since, 42.5% still live; see `bowlroll-grab`'s README for the full breakdown) | ≈ 323,000 ever-existed |
| user | [1, 1,113,492] | 100% | ≈ 1,113,000 |

user's 100% is real, not a measurement artifact of the kind found and
documented in this warrior's Gaia Online sibling project (confirmed here
by checking a genuinely out-of-range id, e.g. 999999999, which does
correctly redirect to `/errors/404.html`) -- bowlroll user profile pages
for ids within the detected signup frontier simply don't appear to 404 at
all, unlike files (which are routinely deleted by their uploaders).

## Tests

```
python3 tests/test_items.py
```

Fully offline (the live frontier-detection call is monkeypatched out, not
exercised).
