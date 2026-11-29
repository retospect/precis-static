---
title: Read a time, convert it, or name a span
summary: what time it is, a timestamp in another zone, how far away a moment is, and a phrase like "last week" as exact UTC bounds
answers:
  - what time is it now, and what day of the week?
  - how do I convert a time to another time zone?
  - how long until, or since, a date?
  - what are the exact dates of "last week" or "last month"?
  - is this epoch number seconds or milliseconds?
---

# Read a time, convert it, or name a span

Do not work out dates, weekdays or zone offsets yourself: daylight saving and month lengths are where it goes wrong. Two actions, both stateless.

## One instant: time/at

- Now, in UTC, in the server's zone and as epoch seconds: get {"path": "time/at"}
- What a timestamp is, and how far from now: get {"path": "time/at", "q": "2026-10-09T14:30:00Z"}
- An epoch number, seconds or milliseconds: get {"path": "time/at", "q": "1791556200"}
- A relative moment: get {"path": "time/at", "q": "in 3 hours"}

`q` reads ISO 8601, RFC 2822, epoch seconds or milliseconds, and `now`, `today`, `tomorrow`, `yesterday`, `in 3 hours`, `2 days ago`, `next monday`, `friday 17:00`, `tomorrow 9am`, `9 Oct 2026 14:30`. Anything else is refused with this list.

A time that names no zone is read as UTC. Say where it is with `zone`, and where to show it with `to`:

- A meeting at 9 in Zurich, for someone in Tokyo: get {"path": "time/at", "q": "tomorrow 9am", "zone": "Europe/Zurich", "to": "Asia/Tokyo"}

Zones are IANA names (`Europe/Zurich`, `America/New_York`, `UTC`), not abbreviations: `CET` and `EST` say nothing about summer time.

`format` renders the instant with strftime, in the `to` zone if one is given: get {"path": "time/at", "q": "today", "format": "%A, %d %B %Y"}

## A span: time/window

For "what happened last week" you need two bounds, not one instant. `time/window` gives them in UTC, the first inclusive and the second exclusive.

- get {"path": "time/window", "q": "last week"}
- get {"path": "time/window", "q": "2026-10-01..2026-10-15"}
- A day in someone's own zone: get {"path": "time/window", "q": "2026-10-09", "zone": "America/New_York"}

It reads an ISO date, a range of two, `recently` (14 days), `last week`, `last month`, `last year`, `about a month ago`, `a few months ago`, and any instant `time/at` reads, widened to its UTC day. The answer says what it read and whether it widened it, and gives the bounds again as `since=..., until=...` to copy into a search that takes them.

A span sent to `time/at` is refused and names the `time/window` call.
