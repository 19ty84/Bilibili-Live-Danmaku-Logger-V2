import time
import requests
import os
import csv

DEFAULT_ROOM_ID = 1779910052
DEFAULT_LOG_FILE_CREATE_INTERVAL = 3600
DEFAULT_LOG_FILE_SAVE_INTERVAL = 60
DEFAULT_REQUEST_INTERVAL = 3
DEFAULT_LOG_LIST_MAX_LENGTH = 60
DEFAULT_LOG_LIST_SHORTENED_LENGTH = 30
DEFAULT_LOGS_EMOTICON = False
DEFAULT_LOGS_EMOTICON_AS_REGULAR_DANMAKU = True

room_id = DEFAULT_ROOM_ID
log_file_create_interval = DEFAULT_LOG_FILE_CREATE_INTERVAL
log_file_save_interval = DEFAULT_LOG_FILE_SAVE_INTERVAL
request_interval = DEFAULT_REQUEST_INTERVAL
log_list_max_length = DEFAULT_LOG_LIST_MAX_LENGTH
log_list_shortened_length = DEFAULT_LOG_LIST_SHORTENED_LENGTH
logs_emoticon = DEFAULT_LOGS_EMOTICON
logs_emoticon_as_regular_danmaku = DEFAULT_LOGS_EMOTICON_AS_REGULAR_DANMAKU


def timeline_to_timestamp(t) -> int:
    s_t = time.strptime(t, "%Y-%m-%d %H:%M:%S")
    mkt = int(time.mktime(s_t))
    return mkt


# Read config file
config_file = open("./config.txt", mode="r", encoding="utf-8")
config = config_file.readlines()
config_file.close()
for str in config:
    try:
        key = str[: str.index("=")].strip()
        value = str[str.index("=") + 1 :].strip()
        if key == "room_id":
            room_id = int(value)
        elif key == "log_file_create_interval":
            log_file_create_interval = float(value)
        elif key == "log_file_save_interval":
            log_file_save_interval = float(value)
        elif key == "request_interval":
            request_interval = float(value)
        elif key == "log_list_max_length":
            log_list_max_length = int(value)
        elif key == "log_list_shortened_length":
            log_list_shortened_length = int(value)
        elif key == "logs_emoticon":
            logs_emoticon = value.lower() in ["true", "1"]
        elif key == "logs_emoticon_as_regular_danmaku":
            logs_emoticon_as_regular_danmaku = value.lower() in ["true", "t", "1"]
    except:
        print("Error in config.txt:")
        print("String", str, "is not valid")
        raise

url = "https://api.live.bilibili.com/xlive/web-room/v1/dM/gethistory"
headers = {
    "Host": "api.live.bilibili.com",
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
}
data = {"roomid": room_id}

nowtime = time.time()
log_create_time = nowtime
log_last_save_time = nowtime

# Open log file
try:
    os.mkdir("./logs")
except FileExistsError:
    pass
log_file_write = open(
    f"./logs/danmaku{int(log_create_time)}.csv", mode="a", encoding="utf-8", newline=""
)
csv_writer_log_file = csv.writer(log_file_write)
log_list = []

emoticon_log_file_write = None
csv_writer_emoticon_log_file = None
if logs_emoticon:
    # Create emoticons log file
    try:
        os.mkdir("./emoticons")
    except FileExistsError:
        pass
    emoticon_log_file_write = open(
        f"./emoticons/emoticons{int(log_create_time)}.csv",
        mode="a",
        encoding="utf-8",
        newline="",
    )
    csv_writer_emoticon_log_file = csv.writer(emoticon_log_file_write)

while 1:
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
            f"./logs/danmaku{int(log_create_time)}.csv",
            mode="a",
            encoding="utf-8",
            newline="",
        )
        csv_writer_log_file = csv.writer(log_file_write)
        if logs_emoticon:
            emoticon_log_file_write = open(
                f"./emoticons/emoticons{int(log_create_time)}.csv",
                mode="a",
                encoding="utf-8",
                newline="",
            )
            csv_writer_emoticon_log_file = csv.writer(emoticon_log_file_write)
    elif nowtime - log_last_save_time > log_file_save_interval:
        # Save log file
        log_file_write.close()
        log_file_write = open(
            f"./logs/danmaku{int(log_create_time)}.csv", mode="a", encoding="utf-8"
        )
        csv_writer_log_file = csv.writer(log_file_write)
        if emoticon_log_file_write:
            emoticon_log_file_write.close()
            emoticon_log_file_write = open(
                f"./emoticons/emoticons{int(log_create_time)}.csv",
                mode="a",
                encoding="utf-8",
            )
            csv_writer_emoticon_log_file = csv.writer(emoticon_log_file_write)
        log_last_save_time = nowtime

    # Get danmaku from live room
    try:
        response_json = requests.post(url=url, headers=headers, data=data).json()
    except:
        print(nowtime, "Failed to get danmaku")
        continue

    # Print and save danmaku
    for content in response_json["data"]["room"]:
        uid = content["uid"]
        nickname = content["nickname"]
        text = content["text"]
        timeline = content["timeline"]
        timestamp = timeline_to_timestamp(timeline)
        msg = [timestamp, timeline, uid, nickname, text]

        emoticon = content["emoticon"]
        is_emoticon = bool(emoticon["emoticon_unique"])
        emoticon_msg = [
            timestamp,
            timeline,
            uid,
            nickname,
            emoticon["emoticon_unique"],
            emoticon["text"],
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
