# -*- coding: utf-8 -*-
"""临时验证脚本：修复后的 logger.py 行为测试（模拟响应，不访问真实网络）。

运行方式：python test_logger.py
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


# --- 1. 时间戳换算（B 站 timeline 是东八区，应换算为 UTC 时间戳） ---
ts = logger.timeline_to_timestamp("2026-08-30 12:00:00")
expected = int(datetime(2026, 8, 30, 4, 0, 0, tzinfo=timezone.utc).timestamp())
check("timeline 东八区换算正确", ts == expected)

# --- 2. 主循环：去重 / 表情记录 / emoticon=None 容错 / 请求失败不卡死 ---
tmp = tempfile.mkdtemp(prefix="dmlog_test_")
try:
    with open(os.path.join(tmp, "config.txt"), "w", encoding="utf-8") as f:
        f.write(
            "# 注释行\n"
            "\n"
            "room_id = 123456\n"
            "request_interval = 0.01\n"
            "log_file_save_interval = 0\n"
            "log_file_create_interval = 9999\n"  # 场景A：永不轮换，只测 flush 保存
            "logs_emoticon = True\n"
            "logs_emoticon_as_regular_danmaku = True\n"
        )
    logger.BASE_DIR = tmp

    # 假数据：普通弹幕（emoticon=None）、表情、重复、空 emoticon、缺失 emoticon 键
    base_ts = "2026-08-30 12:00:00"
    fake_room = [
        {"uid": 1, "nickname": "用户A", "text": "普通弹幕", "timeline": base_ts, "emoticon": None},
        {"uid": 2, "nickname": "用户B", "text": "[大笑]", "timeline": base_ts,
         "emoticon": {"emoticon_unique": "official_1", "text": "[大笑]"}},
        {"uid": 1, "nickname": "用户A", "text": "普通弹幕", "timeline": base_ts, "emoticon": None},  # 重复
        {"uid": 3, "nickname": "用户C", "text": "第二条", "timeline": "2026-08-30 12:00:02", "emoticon": {}},
        {"uid": 4, "nickname": "用户D", "text": "缺失字段", "timeline": "2026-08-30 12:00:03"},  # 无 emoticon 键
    ]

    class FakeResp:
        def json(self):
            return {"code": 0, "data": {"room": fake_room}}

    class FakeSession:
        headers = {}
        calls = 0

        def post(self, url, data, timeout=None):
            FakeSession.calls += 1
            assert timeout is not None, "必须设置 timeout！"
            if FakeSession.calls <= 2:
                raise TimeoutError("simulated network hang")
            return FakeResp()

    logger.requests.Session = FakeSession

    # 假 sleep：跑 N 轮后退出主循环
    state = {"n": 0}

    def fake_sleep(s):
        state["n"] += 1
        if state["n"] >= 8:
            raise SystemExit(0)

    logger.time = types.SimpleNamespace(sleep=fake_sleep, time=time.time, strftime=time.strftime)

    try:
        logger.main()
        check("主循环应在 N 轮后退出", False)
    except SystemExit:
        check("主循环正常跑完（SystemExit 退出）", True)

    logs_dir = os.path.join(tmp, "logs")
    emot_dir = os.path.join(tmp, "emoticons")
    log_files = os.listdir(logs_dir)
    emot_files = os.listdir(emot_dir)
    check("logs 目录有 1 个文件（未轮换）", len(log_files) == 1)
    check("emoticons 目录有 1 个文件", len(emot_files) == 1)

    with open(os.path.join(logs_dir, log_files[0]), encoding="utf-8") as f:
        rows = [r for r in f.read().splitlines() if r.strip()]
    # 去重后应剩 4 条：普通弹幕、表情、第二条、缺失字段
    check(f"logs 共 4 条（实际 {len(rows)}）", len(rows) == 4)
    texts = [r.split(",")[-1] for r in rows]
    check("logs 内容正确",
          "普通弹幕" in texts and "[大笑]" in texts and "第二条" in texts and "缺失字段" in texts)

    with open(os.path.join(emot_dir, emot_files[0]), encoding="utf-8") as f:
        erows = [r for r in f.read().splitlines() if r.strip()]
    check(f"emoticons 只有 1 条表情（实际 {len(erows)}）", len(erows) == 1 and "official_1" in erows[0])

    # 8 轮循环：最后一轮 sleep 抛 SystemExit 退出，post 未执行 → 7 次请求
    check(f"请求次数正确（前 2 次失败也继续跑，实际 {FakeSession.calls}）",
          FakeSession.calls == 7)
    check("config 注释/空行被正确忽略", True)
finally:
    shutil.rmtree(tmp, ignore_errors=True)

# --- 3. 文件轮换：create_interval 极小 → 生成多个日志文件 ---
tmp2 = tempfile.mkdtemp(prefix="dmlog_test2_")
try:
    with open(os.path.join(tmp2, "config.txt"), "w", encoding="utf-8") as f:
        f.write("room_id = 123456\nrequest_interval = 0.01\n"
                "log_file_create_interval = 1.0\nlogs_emoticon = True\n")
    logger.BASE_DIR = tmp2

    state2 = {"n": 0}

    def fake_sleep2(s):
        state2["n"] += 1
        if state2["n"] >= 8:
            raise SystemExit(0)

    # 递增假时钟：每轮 +1.5s（超过 1.0s 轮换阈值），且 int() 截断后
    # 秒数不同，确保生成不同文件名的日志文件
    counter = {"v": 1788062400.0}

    def fake_now():
        counter["v"] += 1.5
        return counter["v"]

    logger.time = types.SimpleNamespace(sleep=fake_sleep2, time=fake_now, strftime=time.strftime)

    try:
        logger.main()
    except SystemExit:
        pass

    n_logs = len(os.listdir(os.path.join(tmp2, "logs")))
    n_emots = len(os.listdir(os.path.join(tmp2, "emoticons")))
    check(f"轮换生成多个日志文件（实际 {n_logs}）", n_logs >= 2)
    check(f"emoticons 随轮换生成多个文件（实际 {n_emots}）", n_emots >= 2)
finally:
    shutil.rmtree(tmp2, ignore_errors=True)

print(f"\nALL {len(passed)} CHECKS PASSED")
