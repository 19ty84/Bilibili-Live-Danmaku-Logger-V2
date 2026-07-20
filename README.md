# Bilibili-Live-Danmaku-Logger-V2
Gets danmaku from a Bilibili live room and logs them in csv files.

## How to use

### config.txt 

Before running the program, first configure the `config.txt` file. `config.txt` looks like:

```
room_id = 1779910052
log_file_create_interval = 3600
log_file_save_interval = 60
request_interval = 3
logs_emoticon = False
logs_emoticon_as_regular_danmaku = True
```

`room_id`: Int. The room ID of your target Bilibili live room. For example, if the link is `https://live.bilibili.com/1779910052`, then the room ID is 1779910052.

`log_file_create_interval`: Float. Number of seconds between creating new log files. It can be set to `inf` so that the program only creates one log file.

`log_file_save_interval`: Float. Number of seconds between saving current log file.

`request_interval`: Float. Number of seconds between two requests. If there are a lot of danmaku in a short time, request interval should be smaller, or it would miss some danmaku.

`logs_emoticon`: Bool. If true, the program will create the `emoticons/` directory and log emoticons in `./emoticons/emoticons{time}.csv`.

`logs_emoticon_as_regular_danmaku`: Bool. If true, the regular danmaku log files in `/logs` directory will include the emoticon logs.

### Run the program

```
python logger.py
```

The first logs will be logged and printed at `request_interval` seconds after the program starts.

## Logs

Logs will be under `log/` directory. If the directory doesn't exist, the program will create it.

Log files are named as `danmaku{time}.csv`. A log file named `danmaku1772302358.csv` means the log starts at time 1772302358.

The rows of the log files are `[timestamp, timeline, uid, nickname, text]`.

## Emoticon Logs

If `logs_emoticon` is true, emoticon logs will be under `emoticons/` directory. If the directory doesn't exist, the program will create it.

Emoticon log files are named as `emoticons{time}.csv`. A log file named `emoticons1772302358.csv` means the log starts at time 1772302358.

The rows of the log files are `[timestamp, timeline, uid, nickname, emoticon["emoticon_unique"], emoticon["text"]]`.
