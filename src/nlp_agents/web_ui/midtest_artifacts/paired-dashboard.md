# 房间使用仪表盘

2026 年 11 月 26 日 · 软件工程第 2 题 · 已交付 · **人工验收通过**

从题目发出到最终交付 **24:33**（1473 秒），该题共 **181 次模型调用**。两项均取自本题的工作台记录。

[团队会话](/?session=4a5475464d8b494d9059d0927db6d6d2&channel=lead) · [本题冻结提交](https://github.com/handsomeboy233/5202nlp/tree/1818255cd783b65eed4f6f39e220b21341643709) · [两轮对照](/midtest/artifacts/paired-comparison.md)

## 验收记录

评测器按下列原有复核依据，于 2026-11-26 10:25:20（香港时间）登记为 `ACCEPTED`。[查看逐题验收报告](/midtest/artifacts/paired-evaluation.md)

用第一题的 CLI 写入 7 笔实际 SQLite 预约，其中 1 笔经 CLI 取消；真实 Chromium 在断网 Docker 的 HTTP 服务上验证了 5 组筛选。11 月 23–24 日有 3 笔有效预约、210 分钟、1 笔取消，取消率 25%；周一最忙，09、10、11 时分别为 120、60、30 分钟。另一天 Boardroom 占用 480 分钟、Focus 空闲，空日期范围显示零。初版分析函数无返回值、页面服务语法错误和跨小时分配错误均经工作台修订，修复后的 10 个运行与页面文件逐字节匹配冻结版本。首次 HTTP 连接时服务仍在启动，待其就绪后复测通过。

## 操作员参与

操作员通过「下一题」发出原题，使用独立样本向团队反馈统计函数返回空值、页面服务语法错误和跨小时分摊错误，在浏览器复核后批准发布。团队请求上限在原会话从 232 调至 264，再调至 280。

## 使用方法

从发布目录运行 python3 -m bookings dashboard，或添加 --no-browser 手动打开本机地址。选择起止日期后可勾选房间，查看预约数、取消率、按小时统计的工作时间占用和闲置房间。工作时间为香港时间 08:00–20:00。

通过同一团队群聊中的「下一题」启动。第一题的冻结交付仍可从结果页单独打开。

[查看仪表盘实测图](/midtest/artifacts/paired-dashboard.png)

## 团队最终交付消息

Frozen and pushed: commit 1818255cd783b65eed4f6f39e220b21341643709 to refs/heads/workbench/4a5475464d8b494d9059d0927db6d6d2.

RELEASE CONTENTS (12 files)
- bookings/__init__.py, __main__.py, core.py — Task 1 files, untouched.
- bookings/cli.py — Task 1 plus the `dashboard` subcommand; rebuilt byte-identical to the reviewed artifact (sha256 b7bbaf8b…), so the other six subcommands are unchanged.
- bookings/dashboard.py — corrected analytics (sha256 31f1e331…).
- bookings/server.py — stdlib loopback server (sha256 5d844cdb…).
- bookings/page.txt, page_js.txt, page_js2.txt, page_js3.txt — the page assets server.py reads at request time.
- README.md (dashboard section + file map) and dashboard_guide.md (346 words).

TWO DEFECTS FIXED THIS ROUND
1. build() returned None — finalization and payload construction were stranded after a `return` in summarise(). compute() now ends by returning _finalise(...); summarise is a single-return pure function.
2. Busiest-hour accounting — all minutes went to the start hour and out-of-window starts raised KeyError. New hour_overlap() allocates min(slot_end, hour_end) − max(slot_start, hour_start) per working hour 08–19 and skips anything outside the window, so 10:00–11:30 gives 10:00=60, 11:00=30 with hourly totals equal to booked time.

VERIFICATION AND ITS LIMITS — please read before accepting
- Operator's independent offline Docker run confirmed the analytics fixture: 3 bookings, 210 minutes, one cancelled, 25%, Monday and 09:00–10:00 busiest, unused Focus present.
- The hour-split fix is verified by inspection only. My sandbox timed out on every call this session, including `print("ok")`, so I could not execute the post-fix fixture. The arithmetic is checkable in the source, but it has NOT been run.
- The page has not been browser-verified. Your Chromium acceptance run is the first visual check; dashboard_guide.md states this explicitly.
- I rewrote tests/test_dashboard.py to fix bugs in the delivered version (four tests were stranded after unittest.main() and never ran; test 6 asserted a non-existent `busiest_day["date"]`) and to add hour-split coverage. Per your instruction the test script is omitted from the release; it remains in my workspace ONLY and is not in the commit, so nothing in the frozen tree has been executed. Treat the release as operator-verified for analytics and unverified for the UI.

## 交付文件

- [README.md](https://github.com/handsomeboy233/5202nlp/blob/1818255cd783b65eed4f6f39e220b21341643709/README.md)
- [bookings/__init__.py](https://github.com/handsomeboy233/5202nlp/blob/1818255cd783b65eed4f6f39e220b21341643709/bookings/__init__.py)
- [bookings/__main__.py](https://github.com/handsomeboy233/5202nlp/blob/1818255cd783b65eed4f6f39e220b21341643709/bookings/__main__.py)
- [bookings/cli.py](https://github.com/handsomeboy233/5202nlp/blob/1818255cd783b65eed4f6f39e220b21341643709/bookings/cli.py)
- [bookings/core.py](https://github.com/handsomeboy233/5202nlp/blob/1818255cd783b65eed4f6f39e220b21341643709/bookings/core.py)
- [bookings/dashboard.py](https://github.com/handsomeboy233/5202nlp/blob/1818255cd783b65eed4f6f39e220b21341643709/bookings/dashboard.py)
- [bookings/page.txt](https://github.com/handsomeboy233/5202nlp/blob/1818255cd783b65eed4f6f39e220b21341643709/bookings/page.txt)
- [bookings/page_js.txt](https://github.com/handsomeboy233/5202nlp/blob/1818255cd783b65eed4f6f39e220b21341643709/bookings/page_js.txt)
- [bookings/page_js2.txt](https://github.com/handsomeboy233/5202nlp/blob/1818255cd783b65eed4f6f39e220b21341643709/bookings/page_js2.txt)
- [bookings/page_js3.txt](https://github.com/handsomeboy233/5202nlp/blob/1818255cd783b65eed4f6f39e220b21341643709/bookings/page_js3.txt)
- [bookings/server.py](https://github.com/handsomeboy233/5202nlp/blob/1818255cd783b65eed4f6f39e220b21341643709/bookings/server.py)
- [dashboard_guide.md](https://github.com/handsomeboy233/5202nlp/blob/1818255cd783b65eed4f6f39e220b21341643709/dashboard_guide.md)

## 交付原文 · dashboard_guide.md

# Meeting Room Dashboard — Usage Guide

A local, offline dashboard for the room manager. It reads the same SQLite
booking records as the CLI, so nothing needs exporting or syncing.

> **Not yet browser-verified by the developer.** Your Chromium run is the first
> visual check of this page.

## Start and stop

```
python3 -m bookings dashboard
python3 -m bookings dashboard --port 8123
```

It prints `Dashboard: http://127.0.0.1:<port>/` and opens your browser.
Stop it with Ctrl-C.

| Option | Meaning |
| --- | --- |
| `--port N` | Preferred port (default 8000; tries 8000–8010 if busy) |
| `--no-browser` | Do not open a browser automatically |
| `--db PATH` | Use a specific SQLite database file |

`BOOKINGS_NO_BROWSER=1` suppresses browser opening. The server binds to
`127.0.0.1` only, so it is **local only**.

## Using the page

Pick a start and end date and press **Apply**, or use the **Last 7 / 28 / 90
days** presets. The default is the last 28 days including today, Hong Kong time
(UTC+8). Toggle rooms with the checkboxes or **All rooms**. Ranges over 731
days are refused. Charts show bookings per room, per day (by ISO week above 62
days), busiest weekday and busiest time. The room table sorts; the cancellations
table lists the 25 most recent.

## Metric definitions

- **Bookings** — non-cancelled bookings starting in the range.
- **Cancel rate** — cancelled ÷ (bookings + cancelled). Cancelled bookings stay
  in history but never count as booked time.
- **Booked time** — clipped to the 08:00–20:00 working window.
- **Capacity** — 720 minutes × days × rooms selected.
- **Utilisation** — booked ÷ capacity: **underused < 25%**, **balanced 25–60%**,
  **heavily used > 60%**.
- **Busiest day / time** — weekday and working hour with the most booked
  minutes, split across the hours each booking touches: 10:00–11:30 adds 60 min
  to 10:00 and 30 min to 11:00, so hourly totals equal booked time.

Use the bands to spot rooms worth reallocating.

## For reference

The page fetches `GET /api/summary?start=YYYY-MM-DD&end=YYYY-MM-DD&room=NAME`
(repeatable `room`); `GET /health` returns `{"ok":true}`.
