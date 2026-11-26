# 会议室预约系统

2026 年 11 月 26 日 · 软件工程第 1 题 · 已交付 · **人工验收通过**

从题目发出到最终交付 **7:43**（463 秒），该题共 **97 次模型调用**。两项均取自本题的工作台记录。

[团队会话](/?session=4a5475464d8b494d9059d0927db6d6d2&channel=lead) · [本题冻结提交](https://github.com/handsomeboy233/5202nlp/tree/032eff82deb5cb436c060f47acf9b39834a31161) · [两轮对照](/midtest/artifacts/paired-comparison.md)

## 验收记录

评测器按下列原有复核依据，于 2026-11-26 10:25:20（香港时间）登记为 `ACCEPTED`。[查看逐题验收报告](/midtest/artifacts/paired-evaluation.md)

在断网 Docker 中通过实际 CLI 创建预约、拒绝重叠、接受首尾相接时段、取消后重新查询并重订，SQLite 保留原取消记录。20 个同时抢同一时段的进程得到 1 笔成功和 19 笔明确冲突。首轮冻结稿因 README 推荐共享盘被退回，修订稿限定单主机本地数据库并说明一致备份；GitHub 私有分支的提交、目录树和五个文件均已核对。

## 操作员参与

操作员补充持久化、并发及发布要求，独立运行并发测试，退回了将 SQLite WAL 数据库放在网络共享盘的说明。修正为同主机本地路径后，审批并回读了最终提交。

## 使用方法

从发布目录运行 python3 -m bookings init，再运行 python3 -m bookings avail 查看空档。BOOKING_DB 可指向同一主机本地文件；命令行可按房间、起始时间、时长和预订人预约，并按预约编号取消。

## 团队最终交付消息

Meeting room booking system delivered and pushed to branch workbench/4a5475464d8b494d9059d0927db6d6d2 as commit 032eff82deb5cb436c060f47acf9b39834a31161.

WHAT IT IS
A local, stdlib-only Python 3 CLI backed by SQLite, in Hong Kong time. Two reported problems are solved by design:
- No double bookings: a PARTIAL UNIQUE index on (room_id, slot_start) for live rows plus a BEGIN IMMEDIATE transaction. The database, not application logic, is the arbiter, so simultaneous requests yield exactly one booking. My own check: 16 threads racing one slot -> 1 success, 15 clean "SLOT CONFLICT" errors, exactly 1 live row. The requester independently reproduced this with 20 concurrent processes.
- No stale records: cancellation is soft (cancelled_at / cancelled_by retained, visible in `history`), the slot returns to availability and is re-bookable, and a second cancel or unknown id is refused. Adjacent slots (14:00-15:00 + 15:00-16:00) are allowed.

USAGE: python3 -m bookings init | rooms | avail --date D [--room R] | book --room R --start "D HH:MM" --minutes N --who NAME [--title T] | cancel --id N [--who NAME] | history [--limit N] [--live-only]; --db on every command, default $BOOKING_DB then ./bookings.sqlite3. Errors print `error: <msg>` to stderr with exit 1, never a traceback.

RELEASE CONTENTS (exactly 5 text files, verified against the commit manifest hashes): bookings/__init__.py, bookings/core.py, bookings/cli.py, bookings/__main__.py, README.md. No databases, WAL/SHM files, caches, tests, credentials or editor scratch files.

REVISION AFTER YOUR REVIEW: the README no longer suggests a shared drive. It now says to keep one local directory on a single host with optional remote login, explicitly forbids SMB/NFS/cloud-synced folders (WAL requires same-host processes), and documents consistent backup via the SQLite backup API (I ran that command successfully) or after all processes are closed. Code is unchanged from the version you already exercised.

CHECKED MYSELF: CLI entry point end-to-end in the sandbox (init, book, adjacent book, overlap refusal, avail, cancel, freed slot, history, uninitialised-db error) and the 16-thread race above. One limitation: my 20-process CLI race attempts hit the sandbox's 10-second wall clock, so the multiprocess evidence is the requester's run plus my in-process thread race, not my own process-level count.

NOT DONE / HONEST GAPS: the QA specialist was blocked by artifact authorization, so its 41 spec-derived tests (artifact-14a3a9f63a2947739e68d5f4041f160a, in its private workspace, not released) were never executed - no pass/fail claim is made. There is no authentication (booker/canceller names are self-declared) and no per-user permissions; suitable for a trusted shared team, not for untrusted access. Housekeeping (`purge_expired`) exists in the API but is not exposed on the CLI.

## 交付文件

- [README.md](https://github.com/handsomeboy233/5202nlp/blob/032eff82deb5cb436c060f47acf9b39834a31161/README.md)
- [bookings/__init__.py](https://github.com/handsomeboy233/5202nlp/blob/032eff82deb5cb436c060f47acf9b39834a31161/bookings/__init__.py)
- [bookings/__main__.py](https://github.com/handsomeboy233/5202nlp/blob/032eff82deb5cb436c060f47acf9b39834a31161/bookings/__main__.py)
- [bookings/cli.py](https://github.com/handsomeboy233/5202nlp/blob/032eff82deb5cb436c060f47acf9b39834a31161/bookings/cli.py)
- [bookings/core.py](https://github.com/handsomeboy233/5202nlp/blob/032eff82deb5cb436c060f47acf9b39834a31161/bookings/core.py)

## 交付原文 · README.md

# Meeting Room Booking

A small local application that replaces the shared spreadsheet. It keeps every
booking in one SQLite file, refuses double bookings even when several people
book the same second, and keeps cancelled bookings in the history so records
never silently go stale.

All times are **Hong Kong time (UTC+8)**. Python 3.9+ and the standard library
only: nothing to install.

## Setup

```bash
cd <folder containing this README and the bookings/ directory>
python3 -m bookings init                 # creates bookings.sqlite3 with 3 rooms
```

### Where to keep the database (important)

Run the tool on **one host** (for example a small shared team machine or server),
with **one local directory** holding the database file, and let everyone either
log in to that host or run commands there remotely (`ssh`). All users then read
and write the same file, which is what prevents double bookings.

```bash
mkdir -p /srv/meeting-rooms
export BOOKING_DB=/srv/meeting-rooms/bookings.sqlite3
python3 -m bookings init                 # run once, from one machine
```

Add `--db /srv/meeting-rooms/bookings.sqlite3` to any command to be explicit.
`--db` wins over `BOOKING_DB`, which wins over `./bookings.sqlite3`.

**Do not put the database on a network filesystem** — not SMB/CIFS, not NFS, and
not a cloud-synced folder such as OneDrive, Dropbox or iCloud Drive. SQLite's
WAL journal mode (used here) requires all processes to be on the same host, and
file locking over network or sync tools is unreliable; keeping the file remote
that way re-introduces exactly the lost-update problems this tool removes. See
<https://www.sqlite.org/wal.html>.

### Backup

The database is one file plus its `-wal` and `-shm` side files; copy them as a
set, never the `.sqlite3` file alone, or use SQLite's online backup API (for
example `python3 -c "import sqlite3;s=sqlite3.connect('/srv/meeting-rooms/bookings.sqlite3');d=sqlite3.connect('/srv/meeting-rooms/backup.sqlite3');s.backup(d);d.close();s.close()"`).
The simplest consistent backup is taken **after all processes have closed** and
then copying `bookings.sqlite3` together with `bookings.sqlite3-wal` (if
present) and `bookings.sqlite3-shm` to the backup location.

## Daily use

### 1. Check what is free

```bash
python3 -m bookings avail --date 2025-07-01
python3 -m bookings avail --date 2025-07-01 --room Focus   # one room
python3 -m bookings avail                                  # today in HK
```

Each room lists its bookings (`#id`, time, who) and the **free windows** in
working hours 08:00–20:00. This is the answer to "is the boardroom free at 3?".
Rooms are also listed with `python3 -m bookings rooms`.

### 2. Book a slot

```bash
python3 -m bookings book --room Harbour --start "2025-07-01 14:00" \
        --minutes 60 --who Alice --title "Sprint sync"
```

`--room` accepts the room id (`2`) or its name (`harbour`, any case).
`--start` is `"YYYY-MM-DD HH:MM"` in HK time; `--minutes` is the length.
The tool prints the new booking id — note it, because you cancel by id.

If someone already holds an overlapping slot you get a refusal, not a second
booking:

```
error: SLOT CONFLICT: Harbour is already booked 14:00-15:00 by Bob. Overlaps requested 14:30-15:30.
```

**Adjacent slots are allowed.** 14:00–15:00 and 15:00–16:00 coexist, so back-to-
back meetings work; only real overlap is refused.

### 3. Cancel a booking

```bash
python3 -m bookings cancel --id 7 --who Alice
```

The slot becomes free again immediately, and the record is **not deleted**: it
is marked cancelled with who cancelled it and when. Cancelling twice, or
cancelling an id that does not exist, is refused with a clear message.

### 4. Review the record

```bash
python3 -m bookings history               # newest 50, live and cancelled
python3 -m bookings history --live-only   # current bookings only
```

```
ID  STATUS     ROOM   SLOT                    BOOKED BY  TITLE    CANCELLED BY @ TIME
2   LIVE       Focus  2025-07-01 10:00-10:30  Bob                 -
1   CANCELLED  Focus  2025-07-01 09:00-10:00  Alice      Standup  Alice @ 2025-06-30 17:12
```

## Why double bookings cannot happen

The database itself enforces it. A unique index covers `(room, slot start)`
for live bookings only, and each booking runs inside a single `BEGIN IMMEDIATE`
transaction, so two people submitting the same slot at the same moment cannot
both succeed — the slower one gets `SLOT CONFLICT`. This was verified with 16
simultaneous requests for one slot: exactly one booking was created, the other
15 received clean conflict messages. Because the unique index only covers
non-cancelled rows, cancelling frees the slot while history stays intact.

## Commands at a glance

| Command | Purpose |
| --- | --- |
| `init [--no-seed]` | create the database and the demo rooms |
| `rooms` | list room id, name, capacity |
| `avail [--date D] [--room R]` | bookings and free windows for a day |
| `book --room R --start "D HH:MM" --minutes N --who NAME [--title T]` | book a slot |
| `cancel --id N [--who NAME]` | cancel a booking, keep it in history |
| `history [--limit N] [--live-only]` | recent bookings, cancellations included |

Add `--db PATH` to any command to choose the database file. Errors go to stderr
with exit code 1 and never print a traceback, so the tool is safe to run from a
shortcut or a small script.

## Files

```
bookings/__init__.py    public API (init_db, book, cancel, availability, history)
bookings/core.py        SQLite schema, atomic booking/cancel logic
bookings/cli.py         command-line interface
bookings/__main__.py    enables `python3 -m bookings`
```

The database file (`bookings.sqlite3` plus `-wal`/`-shm` side files) is created
at run time and is not part of the release; back it up as described above.
