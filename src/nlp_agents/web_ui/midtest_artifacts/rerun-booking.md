# 会议室预约系统

2026-11-25 · 中期原题 · 第 1 题

[打开本轮团队工作台](/?session=43a0cac79ad84315b7aadb78f38e73fb&channel=lead)

Agent 已推送，远端提交、目录树及全部文件对象已核对。[打开冻结版本](https://github.com/handsomeboy233/5202nlp/tree/c2308655d47be63b2515a4b5d75296c984657069)

## 本轮核验

用断网、只读挂载的 Python 3.12 Docker 容器运行本轮的 booking_cli.py，数据库放在临时目录。独立测试覆盖新建预约、重叠拒绝、相邻时段接受、取消、可用时段查询、取消后重订和重新读取记录。对同一房间同一时段并发提交 20 笔预约，成功数为 1。Linux 下的共享使用应走带文件锁的 booking_cli.py 入口，直接调用底层模块会跳过这项保护。

## 本次提交的文件

- [USAGE.md](https://github.com/handsomeboy233/5202nlp/blob/c2308655d47be63b2515a4b5d75296c984657069/USAGE.md)
- [booking_cli.py](https://github.com/handsomeboy233/5202nlp/blob/c2308655d47be63b2515a4b5d75296c984657069/booking_cli.py)
- [booking_system.py](https://github.com/handsomeboy233/5202nlp/blob/c2308655d47be63b2515a4b5d75296c984657069/booking_system.py)

## 原始交付 · USAGE.md

# Meeting Room Booking — Usage Guide

A small local tool that replaces the shared spreadsheet. It keeps room bookings
in one JSON file and **refuses any booking that would overlap an existing one in
the same room on the same date**, so double bookings cannot happen. Cancelling
frees the slot immediately but keeps the record, so the history stays accurate.

## Requirements and files

- Python 3.9+ (standard library only — nothing to install, no network needed).
- `booking_system.py` — the booking engine.
- `booking_cli.py` — the recommended entry point. It adds a process lock (see
  *Two people at once* below) and then runs the engine.
- `bookings.json` — created automatically on first run; this is your data.

Times are **Hong Kong time (UTC+8)**. Office hours are **09:00–18:00** on a
**30-minute grid**.

## Quick start

```
python3 booking_cli.py rooms
```

Prints the three rooms (Orchid, Jade, Lotus) with their capacities. This also
creates `bookings.json` the first time.

## Common tasks

**Check availability for a date**

```
python3 booking_cli.py availability --date 2025-06-10
```

Add `--room Jade` to limit it to one room:

```
Availability for 2025-06-10 (HKT, office hours 09:00-18:00)

Jade (capacity 8)
  FREE: 09:00-11:00, 12:00-18:00
  BOOKED:
    11:00-12:00  Bob  [BK-D421BD] "Adjacent"
```

**Book a room**

```
python3 booking_cli.py book --room Jade --date 2025-06-10 \
    --start 10:00 --end 11:00 --booker Alice --title Sprint
```

```
Booking confirmed.
  ID:     BK-A50FF8
  Room:   Jade
  When:   2025-06-10 10:00-11:00 (HKT)
  Booker: Alice
  Title:  Sprint
```

Note the **ID** — you need it to cancel.

**Book an adjacent slot** — back-to-back meetings are allowed. A booking
`11:00-12:00` right after `10:00-11:00` is confirmed normally.

**Try a conflicting booking** — rejected, and nothing is written:

```
ERROR: Slot 10:30-11:30 on 2025-06-10 in Jade clashes with existing booking BK-A50FF8 (10:00-11:00, booked by Alice). No booking was created.
```

**Cancel a booking**

```
python3 booking_cli.py cancel BK-A50FF8
```

```
Booking BK-A50FF8 cancelled - the slot is free again.
  Room: Jade  When: 2025-06-10 10:00-11:00  Booker: Alice
```

The slot reappears as FREE and can be booked again.

**Review the schedule and history**

```
python3 booking_cli.py list            # confirmed bookings only
python3 booking_cli.py list --all      # includes CANCELLED records
python3 booking_cli.py list --date 2025-06-10 --room Jade
```

## Rules the system enforces

- A booking is refused if it **overlaps** any confirmed booking in the **same
  room** and **same date**. Touching endpoints do not overlap, so
  `10:00-11:00` and `11:00-12:00` coexist.
- Times must be on the 30-minute grid and inside 09:00–18:00.
- The same slot in a different room, or on a different date, is fine.
- Cancelling sets the record to `CANCELLED`; it never deletes it.

## Two people at once (locking)

`booking_cli.py` takes an exclusive lock on `bookings.json.lock` for the whole
read-check-write of every command, so simultaneous bookings are processed one
after another and the second is rejected rather than duplicated.

- **Platform:** Linux / other POSIX systems (standard-library `fcntl`). This is
  the deployment target; check it with `python3 booking_cli.py --check-lock`.
- The lock is released automatically if a process is killed, so it cannot go
  stale.
- On Windows (`fcntl` unavailable) the lock is inactive: writes stay atomic but
  simultaneous writers are not serialised. Run `python3 booking_system.py`
  directly only for single-user use.

Use `--data PATH` **before** the command to point at another data file, e.g.
`python3 booking_cli.py --data team.json list`.

## Troubleshooting

- `python3: command not found` — try `python`, or install Python 3.9+.
- **Exit codes:** `0` success, `1` rejected request (overlap, unknown room or
  id, off-grid or out-of-hours times, bad date), `2` command-line usage error.
- Booking id not found — run `list --all` and copy the id exactly.
- `Times must be on a 30-minute grid` — use e.g. `10:00` or `10:30`.
- Corrupt `bookings.json` is reported, never silently overwritten: restore a
  backup or fix the JSON.

## Prototype limitations

- One shared JSON file on one machine — no server, no login or permissions.
- No recurring meetings, room equipment data, or email invitations.
- Times are HKT only; there is no per-user timezone conversion.
