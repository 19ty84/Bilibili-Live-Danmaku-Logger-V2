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

# Base directory of the script: config.txt / logs / emoticons are resolved
# against it, so the program works when started from any working directory.
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Make print output appear immediately (even when redirected to a file or
# pipe), which helps with debugging long-running deployments.
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(line_buffering=True)
    except Exception:
        pass


def timeline_to_timestamp(t) -> int:
    """Convert Bilibili's timeline (UTC+8) to a UTC Unix timestamp.

    The old implementation used time.mktime, which converts using the
    server's local timezone: if the server is not UTC+8 (e.g. a cloud
    server on UTC), all timestamps were shifted by 8 hours.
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
            # Skip empty lines and lines starting with '#'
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
        # Send page origin headers to avoid Bilibili's anti-crawler
        # blocking the request with HTTP 412.
        "Referer": f"https://live.bilibili.com/{room_id}",
        "Origin": "https://live.bilibili.com",
    }
    data = {"roomid": room_id}

    # Reuse a single Session (TCP connection reuse): more stable and less
    # likely to be flagged by the anti-crawler than opening a new connection
    # for every request.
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

    # Consecutive request failures: sustained failures indicate network
    # issues or anti-crawler blocking.
    fail_count = 0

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
            # Save the log: flushing is enough, no need to close and reopen.
            # The old implementation reopened without newline="", which
            # produced blank lines between CSV rows on Windows.
            log_file_write.flush()
            if emoticon_log_file_write:
                emoticon_log_file_write.flush()
            log_last_save_time = nowtime

        # Get danmaku from the live room.
        # Critical fix: a timeout is mandatory. Without it, a stalled
        # connection (network hiccup, unresponsive server) makes requests
        # block forever and the program appears to "freeze" — most likely
        # to happen after long-running periods.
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

        # Validate the response shape: data.room may be missing when
        # blocked by the anti-crawler / the room does not exist / the
        # API changed.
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

                # The emoticon field is null for regular danmaku, so it
                # must be handled defensively; the old implementation
                # crashed with TypeError on emoticon["emoticon_unique"].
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

                # Check if the message exists in log_list
                if msg in log_list:
                    continue

                print(msg)
                log_list.append(msg)
                if logs_emoticon_as_regular_danmaku or not is_emoticon:
                    csv_writer_log_file.writerow(msg)

                if logs_emoticon and is_emoticon and csv_writer_emoticon_log_file:
                    csv_writer_emoticon_log_file.writerow(emoticon_msg)
            except Exception as e:
                # An unexpected field in a single message must not kill
                # the whole program.
                print(
                    f"[{now_str()}] Error processing danmaku: {e!r}, "
                    f"content={content!r}"
                )
                continue


if __name__ == "__main__":
    main()
