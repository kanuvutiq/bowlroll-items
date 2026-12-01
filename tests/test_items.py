#!/usr/bin/env python3
"""Unit tests for bowlroll_items.py (no network needed -- detect_frontier is
monkeypatched, not exercised live)."""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir))
import bowlroll_items as I


def test_state_roundtrip():
    tmp = tempfile.mkdtemp()
    path = os.path.join(tmp, "state.json")
    assert I.load_state(path) == {"file_last_id": 0, "user_last_id": 0}
    I.save_state(path, {"file_last_id": 42, "user_last_id": 7})
    assert I.load_state(path) == {"file_last_id": 42, "user_last_id": 7}
    print("test_items: state load/save round-trips, defaults both kinds to 0")


def test_main_seeds_and_resumes():
    tmp = tempfile.mkdtemp()
    out = os.path.join(tmp, "items.txt")
    state = os.path.join(tmp, "state.json")

    rc = I.main(["--kind", "file", "--out", out, "--state", state,
               "--start", "1", "--end", "10", "--limit", "100", "--quiet"])
    assert rc == 0
    lines = open(out).read().splitlines()
    assert lines == ["file:%d" % i for i in range(1, 11)], lines
    assert I.load_state(state)["file_last_id"] == 10

    # a second run with no --start resumes from state, not from 1 again
    rc = I.main(["--kind", "file", "--out", out, "--state", state,
               "--end", "15", "--limit", "100", "--quiet"])
    assert rc == 0
    lines = open(out).read().splitlines()
    assert lines == ["file:%d" % i for i in range(1, 16)], lines
    assert I.load_state(state)["file_last_id"] == 15
    print("test_items: a run seeds <kind>:<id> lines and advances that "
          "kind's state; a second run resumes from there instead of "
          "restarting at 1")


def test_file_and_user_kinds_track_independent_state():
    tmp = tempfile.mkdtemp()
    out = os.path.join(tmp, "items.txt")
    state = os.path.join(tmp, "state.json")

    I.main(["--kind", "file", "--out", out, "--state", state,
           "--start", "1", "--end", "5", "--limit", "100", "--quiet"])
    I.main(["--kind", "user", "--out", out, "--state", state,
           "--start", "1", "--end", "3", "--limit", "100", "--quiet"])
    lines = open(out).read().splitlines()
    assert lines == ["file:1", "file:2", "file:3", "file:4", "file:5",
                     "user:1", "user:2", "user:3"], lines
    s = I.load_state(state)
    assert s == {"file_last_id": 5, "user_last_id": 3}

    # resuming file: must not be disturbed by the user: run in between
    I.main(["--kind", "file", "--out", out, "--state", state,
           "--end", "7", "--limit", "100", "--quiet"])
    assert I.load_state(state)["file_last_id"] == 7
    assert I.load_state(state)["user_last_id"] == 3
    print("test_items: file:<id> and user:<id> seeding track independent "
          "resume points in the same --state file")


def test_limit_caps_output():
    tmp = tempfile.mkdtemp()
    out = os.path.join(tmp, "items.txt")
    state = os.path.join(tmp, "state.json")
    I.main(["--kind", "file", "--out", out, "--state", state, "--start", "1",
           "--end", "1000", "--limit", "7", "--quiet"])
    lines = open(out).read().splitlines()
    assert lines == ["file:%d" % i for i in range(1, 8)], lines
    assert I.load_state(state)["file_last_id"] == 7
    print("test_items: --limit caps a run and state only advances to what "
          "was actually emitted")


def test_shuffle_does_not_move_resume_point():
    """A shuffled sampling run (for coverage estimation) must not silently
    skip a contiguous range: it is explicitly NOT the real sequential seed."""
    tmp = tempfile.mkdtemp()
    out = os.path.join(tmp, "items.txt")
    state = os.path.join(tmp, "state.json")
    I.main(["--kind", "file", "--out", out, "--state", state, "--start", "1",
           "--end", "100", "--limit", "5", "--order", "shuffle", "--seed", "1",
           "--quiet"])
    lines = open(out).read().splitlines()
    assert len(lines) == 5
    assert I.load_state(state)["file_last_id"] == 0, "shuffle run must not advance state"
    print("test_items: a --order shuffle run samples without moving the "
          "sequential resume point")


def test_survey_writes_nothing():
    tmp = tempfile.mkdtemp()
    out = os.path.join(tmp, "items.txt")
    state = os.path.join(tmp, "state.json")
    I.main(["--kind", "user", "--out", out, "--state", state, "--start", "1",
           "--end", "500", "--survey", "--quiet"])
    assert not os.path.exists(out)
    assert not os.path.exists(state)
    print("test_items: --survey reports the range and writes nothing")


def test_detect_frontier_uses_the_right_field_per_kind():
    fake_response = json.dumps({"files": [
        {"id": 100, "user_id": 5}, {"id": 300, "user_id": 2}, {"id": 200, "user_id": 9},
    ]}).encode("utf-8")

    class FakeResp:
        def read(self):
            return fake_response

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    real = I.urllib.request.urlopen
    I.urllib.request.urlopen = lambda *a, **kw: FakeResp()
    try:
        assert I.detect_frontier("file", log=lambda *_: None, margin=0) == 300
        assert I.detect_frontier("user", log=lambda *_: None, margin=0) == 9
        assert I.detect_frontier("file", log=lambda *_: None, margin=50) == 350
    finally:
        I.urllib.request.urlopen = real
    print("test_items: detect_frontier reads `id` for file and `user_id` "
          "for user off the same latest-files feed")


def main():
    test_state_roundtrip()
    test_main_seeds_and_resumes()
    test_file_and_user_kinds_track_independent_state()
    test_limit_caps_output()
    test_shuffle_does_not_move_resume_point()
    test_survey_writes_nothing()
    test_detect_frontier_uses_the_right_field_per_kind()
    print("test_items: all passed")


if __name__ == "__main__":
    main()
