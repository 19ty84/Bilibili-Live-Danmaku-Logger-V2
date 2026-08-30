import time
import requests
import os
import csv
import sys
from datetime import datetime, timezone, timedelta

DEFAULT_ROOM_ID = 1779910052
DEFAULT_LOG_FILE_CREATE_INTERVAL = 3600
DEFAULT_LOG_FILE_SAVE_INTERVAL = 60
DEFAULT_REQUEST_INTERVAL = 3
DEFAULT_REQUEST_TIMEOUT = 10
DEFAULT_LOG_LIST_MAX_LENGTH = 60
DEFAULT_LOG_LIST_SHORTENED_LENGTH = 30
DEFAULT_LOGS_EMOTICON = False
DEFAULT_LOGS_EMOTICON_AS_REGULAR_DANMAKU = True

room_id = DEFAULT_ROOM_ID
log_file_create_interval = DEFAULT_LOG_FILE_CREATE_INTERVAL
log_file_save_interval = DEFAULT_LOG_FILE_SAVE_INTERVAL
request_interval = DEFAULT_REQUEST_INTERVAL
request_timeout = DEFAULT_REQUEST_TIMEOUT
log_list_max_length = DEFAULT_LOG_LIST_MAX_LENGTH
log_list_shortened_length = DEFAULT_LOG_LIST_SHORTENED_LENGTH
logs_emoticon = DEFAULT_LOGS_EMOTICON
logs_emoticon_as_regular_danmaku = DEFAULT_LOGS_EMOTICON_AS_REGULAR_DANMAKU

# 程序所在目录：config.txt / logs / emoticons 都基于它定位，
# 从任意目录启动 `python <路径>/logger.py` 都不会出错。
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# 让 print 实时输出（重定向到文件/管道时也能立即看到），便于长时间运行后排障
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(line_buffering=True)
    except Exception:
        pass


def timeline_to_timestamp(t) -> int:
    """把 B 站 timeline（东八区时间）换算成 UTC 时间戳。

    原实现用 time.mktime 会按服务器本地时区换算：服务器时区不是东八区
    （如云服务器常见的 UTC）时，时间戳会整体偏移 8 小时。
    """
    dt = datetime.strptime(t, "%Y-%m-%d %H:%M:%S").replace(
        tzinfo=timezone(timedelta(hours=8))
    )
    return int(dt.timestamp())


def now_str() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def main():
    global room_id, log_file_create_interval, log_file_save_interval, request_interval
    global request_timeout, log_list_max_length, log_list_shortened_length
    global logs_emoticon, logs_emoticon_as_regular_danmaku

    # Read config file
    config_path = os.path.join(BASE_DIR, "config.txt")
    try:
        with open(config_path, mode="r", encoding="utf-8") as config_file:
            config = config_file.readlines()
    except FileNotFoundError:
        print(
            f"[{now_str()}] Warning: config.txt not found at {config_path}, "
            "using default values"
        )
        config = []

    for line in config:
        line = line.strip()
        if not line or line.startswith("#"):
            # 忽略空行和 # 开头的注释
            continue
        try:
            key = line[: line.index("=")].strip()
            value = line[line.index("=") + 1 :].strip()
            if key == "room_id":
                room_id = int(value)
            elif key == "log_file_create_interval":
                log_file_create_interval = float(value)
            elif key == "log_file_save_interval":
                log_file_save_interval = float(value)
            elif key == "request_interval":
                request_interval = float(value)
            elif key == "request_timeout":
                request_timeout = float(value)
            elif key == "log_list_max_length":
                log_list_max_length = int(value)
            elif key == "log_list_shortened_length":
                log_list_shortened_length = int(value)
            elif key == "logs_emoticon":
                logs_emoticon = value.lower() in ["true", "t", "1", "yes"]
            elif key == "logs_emoticon_as_regular_danmaku":
                logs_emoticon_as_regular_danmaku = value.lower() in [
                    "true",
                    "t",
                    "1",
                    "yes",
                    "y",
                ]
        except Exception as e:
            print(f"[{now_str()}] Error in config.txt:")
            print(f"[{now_str()}] {line!r} is not valid: {e!r}")
            raise

    url = "https://api.live.bilibili.com/xlive/web-room/v1/dM/gethistory"
    headers = {
        "Host": "api.live.bilibili.com",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        # 带上页面来源，避免被 B 站风控拦截（返回 412）
        "Referer": f"https://live.bilibili.com/{room_id}",
        "Origin": "https://live.bilibili.com",
    }
    data = {"roomid": room_id}

    # 复用同一个 Session（TCP 连接复用），比每次新建连接更稳、更不容易被风控
    session = requests.Session()
    session.headers.update(headers)

    nowtime = time.time()
    log_create_time = nowtime
    log_last_save_time = nowtime

    # Open log file
    log_dir = os.path.join(BASE_DIR, "logs")
    emoticon_dir = os.path.join(BASE_DIR, "emoticons")
    os.makedirs(log_dir, exist_ok=True)

    log_file_write = open(
        os.path.join(log_dir, f"danmaku{int(log_create_time)}.csv"),
        mode="a",
        encoding="utf-8",
        newline="",
    )
    csv_writer_log_file = csv.writer(log_file_write)
    log_list = []

    emoticon_log_file_write = None
    csv_writer_emoticon_log_file = None
    if logs_emoticon:
        # Create emoticons log file
        os.makedirs(emoticon_dir, exist_ok=True)
        emoticon_log_file_write = open(
            os.path.join(emoticon_dir, f"emoticons{int(log_create_time)}.csv"),
            mode="a",
            encoding="utf-8",
            newline="",
        )
        csv_writer_emoticon_log_file = csv.writer(emoticon_log_file_write)

    fail_count = 0  # 连续请求失败次数：长时间失败说明网络异常或被风控

    print(
        f"[{now_str()}] Logger started: room_id={room_id}, "
        f"logs_emoticon={logs_emoticon}, "
        f"logs_emoticon_as_regular_danmaku={logs_emoticon_as_regular_danmaku}"
    )

    while True:
        time.sleep(request_interval)

        nowtime = time.time()

        if len(log_list) > log_list_max_length:
            log_list = log_list[-log_list_shortened_length:]  # Shorten the list

        if nowtime - log_create_time > log_file_create_interval:
            # Create new log file
            log_file_write.close()
            if emoticon_log_file_write:
                emoticon_log_file_write.close()
            log_create_time = nowtime
            log_file_write = open(
                os.path.join(log_dir, f"danmaku{int(log_create_time)}.csv"),
                mode="a",
                encoding="utf-8",
                newline="",
            )
            csv_writer_log_file = csv.writer(log_file_write)
            if logs_emoticon:
                emoticon_log_file_write = open(
                    os.path.join(emoticon_dir, f"emoticons{int(log_create_time)}.csv"),
                    mode="a",
                    encoding="utf-8",
                    newline="",
                )
                csv_writer_emoticon_log_file = csv.writer(emoticon_log_file_write)
        elif nowtime - log_last_save_time > log_file_save_interval:
            # 保存日志：flush 即可，不需要关闭再重开。
            # 原实现 close 后重开时丢了 newline=""，在 Windows 上
            # 会导致 CSV 每行之间出现空行。
            log_file_write.flush()
            if emoticon_log_file_write:
                emoticon_log_file_write.flush()
            log_last_save_time = nowtime

        # Get danmaku from live room.
        # 关键修复：必须设置 timeout。没有超时的话，网络异常（连接挂起、
        # 服务器不响应）时 requests 会永久阻塞，程序看起来就像"卡住"——
        # 长时间运行后最容易遇到这种情况。
        try:
            response_json = session.post(
                url=url, data=data, timeout=(request_timeout, request_timeout)
            ).json()
        except Exception as e:
            fail_count += 1
            if fail_count == 1 or fail_count % 100 == 0:
                print(
                    f"[{now_str()}] Failed to get danmaku "
                    f"({fail_count} consecutive failures): {e!r}"
                )
            continue

        fail_count = 0

        # 校验响应结构：被风控 / 房间不存在 / 接口变更时可能没有 data.room
        try:
            room_msgs = response_json["data"]["room"]
        except (KeyError, TypeError):
            print(
                f"[{now_str()}] Unexpected response: code={response_json.get('code')}, "
                f"message={response_json.get('message')!r}"
            )
            continue

        # Print and save danmaku
        for content in room_msgs:
            try:
                uid = content["uid"]
                nickname = content["nickname"]
                text = content["text"]
                timeline = content["timeline"]
                timestamp = timeline_to_timestamp(timeline)
                msg = [timestamp, timeline, uid, nickname, text]

                # emoticon 字段对普通弹幕是 null，必须容错；
                # 原实现直接 emoticon["emoticon_unique"] 会抛 TypeError
                # 导致整个程序崩溃退出。
                emoticon = content.get("emoticon") or {}
                is_emoticon = bool(emoticon.get("emoticon_unique"))
                emoticon_msg = [
                    timestamp,
                    timeline,
                    uid,
                    nickname,
                    emoticon.get("emoticon_unique", ""),
                    emoticon.get("text", ""),
                ]

                # Check if the message exist in log_list
                if msg in log_list:
                    continue

                print(msg)
                log_list.append(msg)
                if logs_emoticon_as_regular_danmaku or not is_emoticon:
                    csv_writer_log_file.writerow(msg)

                if logs_emoticon and is_emoticon and csv_writer_emoticon_log_file:
                    csv_writer_emoticon_log_file.writerow(emoticon_msg)
            except Exception as e:
                # 单条消息字段异常不应拖垮整个程序
                print(
                    f"[{now_str()}] Error processing danmaku: {e!r}, "
                    f"content={content!r}"
                )
                continue


if __name__ == "__main__":
    main()
