# Bilibili-Live-Danmaku-Logger-V2（中文说明）
[English](README.md) | 中文

从 B 站直播间获取弹幕，并记录到 CSV 文件中。

> 本仓库同时提供英文说明（`README.md`）、中文说明（本文件）和测试脚本（`test_logger.py`）。

## 使用方法

### 配置 config.txt

运行前先在 `config.txt` 中配置参数。示例：

```
room_id = 1779910052
log_file_create_interval = 3600
log_file_save_interval = 60
request_interval = 3
request_timeout = 10
logs_emoticon = False
logs_emoticon_as_regular_danmaku = True
```

| 参数                               | 类型   | 说明                                                                                                                           |
| ---------------------------------- | ------ | ------------------------------------------------------------------------------------------------------------------------------ |
| `room_id`                          | 整数   | 目标直播间 ID。例如直播间链接为 `https://live.bilibili.com/1779910052`，则 room_id 为 1779910052                               |
| `log_file_create_interval`         | 浮点数 | 每隔多少秒创建一个新的日志文件。可设为 `inf`，使程序只创建一个日志文件                                                         |
| `log_file_save_interval`           | 浮点数 | 每隔多少秒把当前日志内容写入磁盘                                                                                               |
| `request_interval`                 | 浮点数 | 两次请求之间的间隔秒数。短时间弹幕较多时应调小，否则会漏掉部分弹幕                                                             |
| `request_timeout`                  | 浮点数 | 每次接口请求的超时时间（连接与读取均适用）。**不要移除超时**——没有超时时，连接一旦卡住程序就会永久挂起，表现为运行多天后"卡死" |
| `logs_emoticon`                    | 布尔   | 为 true 时创建 `emoticons/` 目录，并把表情记录到 `./emoticons/emoticons{time}.csv`                                             |
| `logs_emoticon_as_regular_danmaku` | 布尔   | 为 true 时，`/logs` 目录中的普通弹幕日志也会包含表情记录                                                                       |

配置文件中以 `#` 开头的行和空行会被忽略。

### 运行程序

```
python logger.py
```

程序启动 `request_interval` 秒后开始记录并打印弹幕。

## 日志

日志存放在 `logs/` 目录下（不存在时自动创建）。

日志文件命名为 `danmaku{time}.csv`。名为 `danmaku1772302358.csv` 的文件表示日志从时间 1772302358 开始。

日志行格式为 `[timestamp, timeline, uid, nickname, text]`。

其中 `timestamp` 是把 B 站 timeline（东八区时间）换算得到的 UTC 时间戳，无论服务器处于什么时区都准确。

## 表情日志

当 `logs_emoticon` 为 true 时，表情日志存放在 `emoticons/` 目录下（不存在时自动创建）。

表情文件命名为 `emoticons{time}.csv`。名为 `emoticons1772302358.csv` 的文件表示日志从时间 1772302358 开始。

表情日志行格式为 `[timestamp, timeline, uid, nickname, emoticon["emoticon_unique"], emoticon["text"]]`。

## 长时间运行注意事项

- 程序为每次请求设置了超时（见上文 `request_timeout`），网络连接卡住不再会导致程序永久挂起；网络出错时会打印错误信息并持续重试。
- 请求携带 `Referer` / `Origin` 头，避免被 B 站反爬机制拦截（HTTP 412）。
- 单条弹幕字段异常（例如普通弹幕的 `emoticon` 为 null）时，只跳过该条并打印错误，不会导致整个程序崩溃。
- 配置文件路径与日志目录均以脚本所在目录为基准，可以从任意工作目录启动。
- `config.txt` 中以 `#` 开头的行和空行会被忽略。

## 测试

运行 `python test_logger.py` 可执行行为测试（使用模拟响应，不访问真实网络）。

## 协议

[MIT](LICENSE)