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
    assert I.load_state(path) == {"last_id": 0}
    I.save_state(path, {"last_id": 42})
    assert I.load_state(path) == {"last_id": 42}
    print("test_items: state load/save round-trips, defaults to last_id=0")


def test_main_seeds_and_resumes():
    tmp = tempfile.mkdtemp()
    out = os.path.join(tmp, "items.txt")
    state = os.path.join(tmp, "state.json")

    rc = I.main(["--out", out, "--state", state, "--start", "1", "--end", "10",
               "--limit", "100", "--quiet"])
    assert rc == 0
    lines = open(out).read().splitlines()
    assert lines == ["file:%d" % i for i in range(1, 11)], lines
    assert json.load(open(state)) == {"last_id": 10}

    # a second run with no --start resumes from state, not from 1 again
    rc = I.main(["--out", out, "--state", state, "--end", "15",
               "--limit", "100", "--quiet"])
    assert rc == 0
    lines = open(out).read().splitlines()
    assert lines == ["file:%d" % i for i in range(1, 16)], lines
    assert json.load(open(state)) == {"last_id": 15}
    print("test_items: a run seeds file:<id> lines and advances state; a "
          "second run resumes from there instead of restarting at 1")


def test_limit_caps_output():
    tmp = tempfile.mkdtemp()
    out = os.path.join(tmp, "items.txt")
    state = os.path.join(tmp, "state.json")
    I.main(["--out", out, "--state", state, "--start", "1", "--end", "1000",
           "--limit", "7", "--quiet"])
    lines = open(out).read().splitlines()
    assert lines == ["file:%d" % i for i in range(1, 8)], lines
    assert json.load(open(state)) == {"last_id": 7}
    print("test_items: --limit caps a run and state only advances to what "
          "was actually emitted")


def test_shuffle_does_not_move_resume_point():
    """A shuffled sampling run (for coverage estimation) must not silently
    skip a contiguous range: it is explicitly NOT the real sequential seed."""
    tmp = tempfile.mkdtemp()
    out = os.path.join(tmp, "items.txt")
    state = os.path.join(tmp, "state.json")
    I.main(["--out", out, "--state", state, "--start", "1", "--end", "100",
           "--limit", "5", "--order", "shuffle", "--seed", "1", "--quiet"])
    lines = open(out).read().splitlines()
    assert len(lines) == 5
    assert I.load_state(state) == {"last_id": 0}, "shuffle run must not advance state"
    print("test_items: a --order shuffle run samples without moving the "
          "sequential resume point")


def test_survey_writes_nothing():
    tmp = tempfile.mkdtemp()
    out = os.path.join(tmp, "items.txt")
    state = os.path.join(tmp, "state.json")
    I.main(["--out", out, "--state", state, "--start", "1", "--end", "500",
           "--survey", "--quiet"])
    assert not os.path.exists(out)
    assert not os.path.exists(state)
    print("test_items: --survey reports the range and writes nothing")


def main():
    test_state_roundtrip()
    test_main_seeds_and_resumes()
    test_limit_caps_output()
    test_shuffle_does_not_move_resume_point()
    test_survey_writes_nothing()
    print("test_items: all passed")


if __name__ == "__main__":
    main()
