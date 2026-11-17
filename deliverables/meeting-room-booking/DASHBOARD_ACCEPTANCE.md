# Task 2 — Dashboard Technical Acceptance

Date: 2026-11-17. Dashboard SHA-256: `78391b676ddfb641233806817d1e84328b0c297fc99cece875c978071b781478`.
Task 1 source remains `c75eff0604f70505a8cf4956050cf852a6d07f193d4e1c69a41d12cb5b9d30fe`.

The HKGAI team continued Task 2 in the same persistent group. Coordinator feedback corrected the per-room denominator and changed busiest hours to actual occupied minutes. The model's numeric assertions passed, but independent page rendering failed: static CSS braces were interpreted as `str.format` fields. That delivery was rejected. dsh/DeepSeek then repaired CSS escaping, visible total cancellation rate and HTTP 400 responses. The original source, rejection, repair hashes and all call counters remain in the local audit record. This is assisted technical acceptance, not an autonomous benchmark or official grade.

The packaged source passed these nine check groups in a real Docker container. All fixture records are created using the actual booking CLI in a temporary database. The HTTP server is actually started on container loopback; requests change date ranges and cancel a record while it is running.

| Check group | Result |
| --- | --- |
| actual_records_counts_minutes_utilisation_cancellations_and_busy_periods | PASS |
| date_filter_changes_actual_statistics | PASS |
| empty_ranges_and_empty_rooms | PASS |
| partial_hour_occupation | PASS |
| strict_and_reversed_date_validation | PASS |
| http_date_controls_charts_and_actual_summary | PASS |
| http_selected_range_updates_summary | PASS |
| http_bad_ranges_return_400 | PASS |
| http_refresh_reads_actual_cancellation | PASS |

The independent fixture has two rooms and a two-day range: three confirmed bookings, 240 reserved minutes, one cancellation, 25% cancellation rate; Alpha is 12.5% used and Beta 4.1667%, overall 8.3333%. Occupied hourly minutes are 08=60, 09=120, 11=60. After another real cancellation, HTTP shows two confirmed bookings, 180 minutes and 50% cancellation rate. These are synthetic verification records, not real room usage claims.

## Reproduce

From this directory with the Python image cached:

```sh
docker run --rm --network none --read-only --tmpfs /tmp --user "$(id -u):$(id -g)" -e PYTHONDONTWRITEBYTECODE=1 --mount "type=bind,source=$PWD,target=/workspace,readonly" python:3.12-slim python /workspace/dashboard_acceptance_check.py
```

The script exits nonzero on failure and terminates its server. The result snapshot is [dashboard_acceptance_result.json](dashboard_acceptance_result.json). No additional packages, internet or persistent test databases are required.

Task 2 used 24 HKGAI calls (prompt 470945, completion 22461, total 493406 tokens), including retries of incorrect tests and incremental file rewrites. This excludes dsh's development/repair calls, whose usage is not available in this record. Task 1+2 cumulative HKGAI usage is 55 calls / 724573 tokens; all prior failures remain counted. No efficiency improvement is claimed.

Both software tasks have technical acceptance (2/6 overall); the newsroom and fund tasks remain unrun. Task 2 was implemented by the lead role; this run does not establish all four roles contributing. The application is a local MVP with HTML/CSS charts, fixed 08:00–20:00 hours and no authentication/deployment.
