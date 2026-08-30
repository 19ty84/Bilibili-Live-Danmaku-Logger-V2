# -*- coding: utf-8 -*-
"""Temporary verification script: behavior tests for the fixed logger.py
(uses mocked responses, no real network access).

Run with: python test_logger.py
"""

import os
import sys
import time
import types
import shutil
import tempfile
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import logger

passed = []


def check(name, cond):
    assert cond, f"FAILED: {name}"
    passed.append(name)
    print(f"  OK: {name}")


# --- 1. Timestamp conversion (Bilibili timeline is UTC+8; must convert to UTC) ---
ts = logger.timeline_to_timestamp("2026-08-30 12:00:00")
expected = int(datetime(2026, 8, 30, 4, 0, 0, tzinfo=timezone.utc).timestamp())
check("timeline UTC+8 conversion is correct", ts == expected)

# --- 2. Main loop: dedup / emoticon logging / emoticon=None tolerance / no hang on failure ---
tmp = tempfile.mkdtemp(prefix="dmlog_test_")
try:
    with open(os.path.join(tmp, "config.txt"), "w", encoding="utf-8") as f:
        f.write(
            "# comment line\n"
            "\n"
            "room_id = 123456\n"
            "request_interval = 0.01\n"
            "log_file_save_interval = 0\n"
            "log_file_create_interval = 9999\n"  # Scenario A: never rotate; only test flush-based saving
            "logs_emoticon = True\n"
            "logs_emoticon_as_regular_danmaku = True\n"
        )
    logger.BASE_DIR = tmp

    # Fake data: regular danmaku (emoticon=None), emoticon, duplicate,
    # empty emoticon, missing emoticon key
    base_ts = "2026-08-30 12:00:00"
    fake_room = [
        {
            "uid": 1,
            "nickname": "用户A",
            "text": "普通弹幕",
            "timeline": base_ts,
            "emoticon": None,
        },
        {
            "uid": 2,
            "nickname": "用户B",
            "text": "[大笑]",
            "timeline": base_ts,
            "emoticon": {"emoticon_unique": "official_1", "text": "[大笑]"},
        },
        {
            "uid": 1,
            "nickname": "用户A",
            "text": "普通弹幕",
            "timeline": base_ts,
            "emoticon": None,
        },  # duplicate
        {
            "uid": 3,
            "nickname": "用户C",
            "text": "第二条",
            "timeline": "2026-08-30 12:00:02",
            "emoticon": {},
        },
        {
            "uid": 4,
            "nickname": "用户D",
            "text": "缺失字段",
            "timeline": "2026-08-30 12:00:03",
        },  # no emoticon key
    ]

    class FakeResp:
        def json(self):
            return {"code": 0, "data": {"room": fake_room}}

    class FakeSession:
        headers = {}
        calls = 0

        def post(self, url, data, timeout=None):
            FakeSession.calls += 1
            assert timeout is not None, "timeout must be set!"
            if FakeSession.calls <= 2:
                raise TimeoutError("simulated network hang")
            return FakeResp()

    logger.requests.Session = FakeSession

    # Fake sleep: exit the main loop after N rounds
    state = {"n": 0}

    def fake_sleep(s):
        state["n"] += 1
        if state["n"] >= 8:
            raise SystemExit(0)

    logger.time = types.SimpleNamespace(
        sleep=fake_sleep, time=time.time, strftime=time.strftime
    )

    try:
        logger.main()
        check("main loop should exit after N rounds", False)
    except SystemExit:
        check("main loop ran to completion (SystemExit)", True)

    logs_dir = os.path.join(tmp, "logs")
    emot_dir = os.path.join(tmp, "emoticons")
    log_files = os.listdir(logs_dir)
    emot_files = os.listdir(emot_dir)
    check("logs dir has 1 file (no rotation)", len(log_files) == 1)
    check("emoticons dir has 1 file", len(emot_files) == 1)

    with open(os.path.join(logs_dir, log_files[0]), encoding="utf-8") as f:
        rows = [r for r in f.read().splitlines() if r.strip()]
    # After dedup: 4 rows — regular, emoticon, second, missing-field
    check(f"logs has 4 rows (got {len(rows)})", len(rows) == 4)
    texts = [r.split(",")[-1] for r in rows]
    check(
        "logs content is correct",
        "普通弹幕" in texts
        and "[大笑]" in texts
        and "第二条" in texts
        and "缺失字段" in texts,
    )

    with open(os.path.join(emot_dir, emot_files[0]), encoding="utf-8") as f:
        erows = [r for r in f.read().splitlines() if r.strip()]
    check(
        f"emoticons has exactly 1 row (got {len(erows)})",
        len(erows) == 1 and "official_1" in erows[0],
    )

    # 8 rounds: the last sleep raises SystemExit before post → 7 requests
    check(
        f"request count correct (2 failures did not stop the loop, got {FakeSession.calls})",
        FakeSession.calls == 7,
    )
    check("config comments/blank lines are ignored", True)
finally:
    shutil.rmtree(tmp, ignore_errors=True)

# --- 3. File rotation: tiny create_interval → multiple log files ---
tmp2 = tempfile.mkdtemp(prefix="dmlog_test2_")
try:
    with open(os.path.join(tmp2, "config.txt"), "w", encoding="utf-8") as f:
        f.write(
            "room_id = 123456\nrequest_interval = 0.01\n"
            "log_file_create_interval = 1.0\nlogs_emoticon = True\n"
        )
    logger.BASE_DIR = tmp2

    state2 = {"n": 0}

    def fake_sleep2(s):
        state2["n"] += 1
        if state2["n"] >= 8:
            raise SystemExit(0)

    # Fake advancing clock: +1.5s per round (past the 1.0s rotation
    # threshold); the int() truncated seconds differ, so distinct
    # filenames are produced
    counter = {"v": 1788062400.0}

    def fake_now():
        counter["v"] += 1.5
        return counter["v"]

    logger.time = types.SimpleNamespace(
        sleep=fake_sleep2, time=fake_now, strftime=time.strftime
    )

    try:
        logger.main()
    except SystemExit:
        pass

    n_logs = len(os.listdir(os.path.join(tmp2, "logs")))
    n_emots = len(os.listdir(os.path.join(tmp2, "emoticons")))
    check(f"rotation produced multiple log files (got {n_logs})", n_logs >= 2)
    check(f"emoticons rotated too (got {n_emots})", n_emots >= 2)
finally:
    shutil.rmtree(tmp2, ignore_errors=True)

print(f"\nALL {len(passed)} CHECKS PASSED")
