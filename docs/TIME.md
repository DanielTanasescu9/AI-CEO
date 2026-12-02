# schedule clock

`aiceo/scheduling_time.py` supplies pure schedule validation and time arithmetic.
It does not read the application database, run jobs, call providers, grant
permissions, approve actions, or create financial reservations. The scheduling
engine owns those operations and persists UTC due times and occurrence receipts
over the existing canonical worker.

The implementation uses Python's standard library, including `zoneinfo`. No new
mandatory runtime dependency or configurable executable expression is introduced.

## Public interface

| Function | Result and boundary behavior |
| --- | --- |
| `normalize(config)` | A new strict JSON-compatible dictionary. Validates every field, rejects unknown fields, normalizes timestamps to UTC ISO strings, normalizes cron field spacing and numeric spelling, and supplies the supported cron DST policy. Does not mutate its input. |
| `next_due(config, after, inclusive=False)` | An aware UTC `datetime`, or `None`. The default result is strictly after `after`. `inclusive=True` permits an occurrence exactly at that instant. An occurrence cannot precede the definition's anchor. |
| `preview(config, after, count=5, inclusive=False)` | At most `count` ordered, distinct UTC datetimes. `count` must be an integer from 1 through 10. Inclusion applies only to the first result. |
| `is_due(config, instant)` | Whether the exact instant is an occurrence. Does not round times or search forward. |
| `count_between(config, start, end)` | Exact integer count in the half-open range `[start, end)`. Requires an ordered range of at most five calendar years. Produces no list of occurrences. |

All reference times passed to these functions must be timezone-aware `datetime`
objects. Each is converted to UTC before comparisons and elapsed-time arithmetic.
Configuration timestamp fields must be explicit offset-aware ISO 8601 **strings**.
Naive values fail instead of inheriting the machine's local zone.

Configuration and argument errors raise `ScheduleTimeError`, a `ValueError`
subclass. Every public function validates supplied configuration, including
previously persisted dictionaries. An application must also check its persisted
configuration hash, permissions and lifecycle at admission; clock validation does
not replace those checks.

## Timing definitions

Every definition requires `kind` and `timezone`. The timezone must be an available
IANA key, for example `UTC`, `Europe/Copenhagen`, `Asia/Kathmandu` or
`Australia/Lord_Howe`. Offset strings such as `UTC+01:00` are not IANA keys.
Absolute paths, traversal, machine-local aliases and the `posix/` and `right/`
namespaces are rejected. IANA zone keys are case-sensitive and are not guessed.

### One shot

```json
{
  "kind": "once",
  "timezone": "Europe/Copenhagen",
  "at": "2026-11-27T09:00:00+01:00"
}
```

This identifies the instant `2026-11-27T08:00:00+00:00`. The exact offset in `at`
defines the instant. Its timezone field provides the named presentation context;
the numeric offset need not equal that zone's offset. This also allows an owner
to specify the second occurrence of an autumn repeated time unambiguously.
The cron fold policy does not alter an explicit one-shot instant.

### Elapsed-time interval

```json
{
  "kind": "interval",
  "timezone": "Europe/Copenhagen",
  "start_at": "2026-11-27T08:00:12.123456Z",
  "seconds": 3600
}
```

Occurrences are `start_at + n × seconds` in UTC for integers `n >= 0`.
`seconds` must be an integer from 60 through 31,536,000; booleans, strings and
fractional numbers are rejected. The anchor's seconds and microseconds are
preserved. Downtime does not move the anchor or make the next occurrence relative
to a worker restart.

An hourly interval remains 3,600 elapsed seconds across daylight-saving changes.
It can therefore produce two different UTC occurrences displaying the same local
hour in autumn. Use a cron definition when the intended rule is a local clock
time such as 09:00 each weekday.

### Numeric five-field cron

```json
{
  "kind": "cron",
  "timezone": "Europe/Copenhagen",
  "start_at": "2026-11-27T00:00:00Z",
  "expression": "0 9 * * 1-5",
  "dst_policy": "skip_gap_first_fold"
}
```

This runs at local 09:00 on Monday through Friday, at or after the explicit UTC
anchor. `dst_policy` may be omitted; normalization supplies
`skip_gap_first_fold`. No other policy is currently accepted. Cron occurrences
have zero local seconds and microseconds. A historical zone whose UTC offset
includes seconds can consequently have a UTC due time whose seconds are nonzero.

| Field | Numeric range |
| --- | --- |
| Minute | 0–59 |
| Hour | 0–23 |
| Day of month | 1–31 |
| Month | 1–12 |
| Day of week | 0–7, with both 0 and 7 identifying Sunday |

Supported field forms are a number, a comma-separated numeric list, an inclusive
range, `*`, and a positive step applied to a number, range or `*`.

Examples:

- `5,20,35,50` selects those minutes.
- `5-35/15` selects 5, 20 and 35.
- `5/15` starts at 5 and steps through that field's maximum: 5, 20, 35, 50 for
  minutes.
- `*/15` selects 0, 15, 30 and 45 for minutes.
- `6-7` in the weekday field selects Saturday and Sunday.

A star-based field (`*` or `*/step`) must occupy its entire field; redundant
mixtures such as `*,1` are rejected. Steps must be at least 1 and no greater than
the size of the field. Ranges must ascend; wrapping `5-1` weekday ranges are
rejected. Overlapping lists and the two Sunday spellings do not cause duplicate
occurrences.

The complete expression is limited to 256 ASCII characters, each field to 180
characters, and each list to 60 atoms. Whitespace is limited to spaces and tabs.
There must be exactly five fields. Seconds/year fields, month or weekday names,
macros (`@daily`), `?`, `L`, `W`, `#`, arbitrary expressions and executable text
are unsupported.

### Day-of-month/day-of-week rule

Month must always match. If both day fields are explicit numeric restrictions,
either matching day field satisfies the date. If either field is star-based,
both field value sets must match.

Examples:

- `0 9 13 * 5`: every Friday **or** the 13th of the month, with one occurrence
  when both match.
- `0 9 * * 5`: Fridays.
- `0 9 */2 * 5`: Fridays whose day of month belongs to `1,3,5,...,31`.
- `0 9 1-31 * 5`: every day. The explicitly restricted day-of-month list already
  matches every valid date, so the OR rule is satisfied.

Impossible date combinations are rejected during normalization. For example,
`0 0 30 2 *` can never run. `0 0 30 2 1` is valid because its restricted weekday
field permits Mondays in February. February 29 is valid even though it does not
occur in every year.

## DST and calendar behavior

Cron follows one explicit policy:

1. **Nonexistent local time:** skip it. Copenhagen local 02:30 on 29 March 2026
   does not exist. A daily 02:30 cron runs on 28 March and 30 March without
   shifting the skipped occurrence to 03:30.
2. **Repeated local time:** use the first/earliest UTC occurrence exactly once.
   Copenhagen local 02:30 on 25 October 2026 runs at 00:30 UTC; the 01:30 UTC
   interpretation is not another occurrence.

The implementation attaches `fold=0`, converts to UTC and converts back to the
same named zone. A mismatched wall time is a gap and is rejected. Python defines
`fold=0` as the earlier interpretation of an ambiguous local time. No fixed
one-hour offset assumption is used. Tests also cover the half-hour transitions
on Lord Howe Island, fractional-hour zones and Apia's skipped calendar day.

The Gregorian calendar and Python datetimes are used directly; no 32-bit Unix
timestamp conversion is involved. Leap days, the non-leap century year 2100 and
dates after 2038 are supported. Python's representable year range remains
1–9999. Arithmetic that has no representable next instant returns `None`.

## Search and count bounds

`next_due` seeks from the later of `after` and the configured anchor. Cron visits
local calendar dates from that date to the five-year anniversary, excluding the
anniversary date. A February 29 anniversary is clamped to February 28. The hard
cap is **1,827 calendar dates**. On each eligible date it considers only compiled
hour/minute combinations, and it uses binary search to avoid replaying earlier
times on the first date. It never scans every minute of nonmatching years or
searches without a fixed horizon. Compiled cron definitions use a bounded cache
of 256 entries.

For a one-shot schedule, `None` means its sole occurrence is not eligible. For a
recurring schedule, `None` can mean that the next occurrence lies outside the
search horizon. It is **not** proof of permanent exhaustion. For example, the
next February 29 after 2096 is in 2104 because 2100 is not a leap year. The owning
engine must report a horizon limitation instead of silently marking that cron
complete or skipping forward indefinitely.

`count_between` uses exact integer interval arithmetic. Fixed IANA UTC/GMT zones
use date matching and binary searches, so millions of minutely occurrences need
only a bounded calendar-date scan. Other zones validate each eligible local
candidate with the same round-trip DST rule. They visit at most 1,440 candidates
per matching day and at most the requested five-year window plus adjacent local
boundary dates. This keeps exact results without relying on the unsafe
assumption that equal daily endpoint offsets prove the absence of a transition.
The owning engine imposes a shorter recovery horizon before calling this method.

An implementation-time measurement on the provided Linux/Python 3.12 runtime
counted the UTC year 2026's 525,600 minutely occurrences in about 0.002 seconds.
The same UTC window for Copenhagen contained 525,540 occurrences under the
first-fold policy and took about 0.81 seconds. These are local observations,
not a service-level guarantee or a substitute for deployment load tests.

## Time-zone data and reproducibility

Python `zoneinfo` uses the installed system IANA database, with the optional
first-party `tzdata` package as its fallback. If no matching data is installed,
the definition fails with a clear unavailable-zone error. This module neither
downloads data nor silently falls back to the machine's local timezone.

Results are deterministic for the same configuration, reference instant and
installed time-zone rules. Governments and IANA database updates can change
future rules. Operators should manage those updates, review affected previews
and preserve already persisted UTC occurrence identifiers. The clock module
does not claim to pin a timezone database version inside each schedule.

Primary Python references, consulted 26 November 2026:

- [zoneinfo: IANA support, data sources and fold behavior](https://docs.python.org/3/library/zoneinfo.html)
- [PEP 495: first-fold semantics and missing local times](https://peps.python.org/pep-0495/)

## Verification

`tests/test_milestone30_time.py` is independent of databases, network services,
workers and the system clock. It checks strict validation, stable elapsed-time
anchors, exact boundaries, preview limits, numeric cron grammar and day rules,
leap years, DST gaps and first folds, non-hour changes, named-zone availability,
date-line shifts, efficient UTC counts, exact DST counts and bounded searches.

Run it from the application root using the project's supplied test dependencies:

```bash
python -m pytest -q tests/test_milestone30_time.py
```

Persisted scheduling, permissions, quotas, occurrence claims, restarts, admission
and canonical worker settlement are covered by the engine/API tests and the
canonical master handover. The clock tests alone do not establish those gates.
