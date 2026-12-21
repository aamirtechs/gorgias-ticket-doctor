# Changelog

## Unreleased

* Add `--business-hours MON-FRI 09:00-17:00` to count
  first response times, including unanswered waits and
  the median, in local working hours. Without the flag,
  first response still uses clock hours.

## 1.0.0 - 2026-12-19

Initial release.

* Offline audit of one Gorgias tickets CSV export, one
  ticket per row. Only the Ticket ID or Subject column
  is required; a file with neither is rejected with
  exit 2. Header matching is case-insensitive and folds
  underscores, hyphens, and parentheses to spaces, so
  First Response Time (minutes) matches and its plain
  numbers read as minutes. Absent optional columns
  switch their checks off.
* Statuses read as open, snoozed, or closed: Solved and
  Resolved read as closed, Pending reads as open, and a
  "Snoozed until" status carries its wake-up date.
  Priorities are Low, Normal, High, and Urgent, with
  Medium reading as Normal and Critical as Urgent.
  Channels fold by spelling, so Live Chat reads as chat
  and Messenger as facebook in the channel mix.
* Errors: unassigned open tickets, open tickets with no
  first response past the target, closed tickets with
  no first response, urgent tickets open too long,
  snoozed tickets past their snooze date, open or
  snoozed tickets carrying a closed date, dates that
  read backwards, duplicate open tickets from the same
  customer with the same or near-same subject, missing
  or invalid customer email on email tickets, empty or
  placeholder subjects outside chat and social
  channels, missing or invalid status, invalid
  priority, invalid or future dates (a future snoozed
  until date is a plan, never flagged), invalid
  messages counts and CSAT scores, empty or duplicate
  ticket ids, malformed rows.
* Warnings: stale open tickets by last activity, slow
  first responses, high priority tickets open too long,
  stale snoozed tickets, unassigned snoozed and closed
  tickets, closed tickets with no closed date, reopened
  smells (updated after the closed date), low CSAT (2
  or below) on closed tickets, CSAT recorded before
  closing, open tickets with many messages, closed
  tickets with no messages, order-related tags with no
  order linked, tag case variants (minority spelling
  only), duplicate tags, missing or unknown channel,
  missing priority or created date, missing email or
  empty subject on chat and social channels, resolution
  time mismatches and unreadable durations.
* Dates accept ISO 8601 and common export forms. First
  response and resolution values accept a timestamp or
  a duration (plain hours, clock form, unit form, or
  plain minutes or seconds when the header says so).
  CSAT accepts a 1 to 5 score, a fraction, a percent,
  and satisfied or unsatisfied words.
* Report: open, snoozed, and closed counts, health
  score (100 minus (100 times errors plus 20 times
  warnings) divided by tickets, floored at 0), audit
  date and thresholds, median first response, CSAT
  average and response rate over closed tickets with
  the low count, missing order link share, busiest
  agent and agent open-load balance, status, channel
  mix, and priority breakdowns, top tags, open tickets
  per agent, per-ticket health table ranked riskiest
  first, findings by code, findings grouped by code.
* Flags: `--format text|json|csv`, `--json`, `--check`,
  `--strict`, `--fail-on error|warning|never`,
  `--first-response-hours`, `--stale-days`,
  `--dup-days`, `--urgent-days`, `--high-days`,
  `--many-messages`, `--as-of`, `--verbose`,
  `--max-examples`, `--out`. Exit codes 0 clean at the
  fail level, 1 findings at or above it, 2 file or
  usage error.
* Samples: `samples/clean.csv` (8 tickets, health 100,
  exit 0), `samples/warnings-only.csv` (11 tickets, 0
  errors, 10 warnings, health 82, exit 0 by default and
  1 with `--strict`), `samples/sample.csv` (32 data
  rows, one malformed, 31 tickets, 23 errors, 18
  warnings, health 15, exit 1), all run with
  `--as-of 2026-12-19`.
* Judgment calls: missing email and empty subject are
  warnings on chat and social channels and errors
  elsewhere; duplicates cover not-closed tickets and
  near-same subjects; tag case variants flag only the
  minority spelling; CSAT is averaged over closed
  tickets; a resolution timestamp never fills a missing
  closed date; agent load imbalance is a summary line,
  not a finding; thresholds are strict, exactly at the
  limit is not flagged.
* Zero dependencies, Python 3.9 or newer. 136 tests.
