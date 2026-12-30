# gorgias-ticket-doctor

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://github.com/aamirtechs/gorgias-ticket-doctor/blob/main/LICENSE) [![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](https://github.com/aamirtechs/gorgias-ticket-doctor/issues)

A zero-dependency Python CLI that audits a Gorgias
tickets CSV export offline. Gorgias will happily keep an
open ticket with no assignee, a snoozed ticket that never
woke up, the same refund request filed twice by the same
customer, a closed ticket the customer scored 1 out of 5,
a Refund tag and a refund tag splitting every saved view,
and an order ticket with no order linked, and nobody
notices until the CSAT report, the channel mix, or the
agent workload table quietly stops adding up. Gorgias's
own statistics chart the data as recorded. This tool
audits the export itself for the contradictions: status
and closed date disagreeing, stale and unreplied open
work, snoozes past their date, duplicate open tickets,
low CSAT with no follow-up, tag case variants, and
missing order links.

It runs on your own machine, in CI, or inside a cleanup
script, with no account, no API token and no network. No
ticket data leaves the machine, which matters when the
file carries customer emails and order numbers.

Try it in your browser, no install needed:
[live demo](https://aamirtechs.github.io/gorgias-ticket-doctor/).
The demo runs the same audit locally in the page, so the
CSV never leaves your machine there either.

## Install

Requires Python 3.9 or newer. No dependencies beyond the
standard library.

```bash
pip install gorgias-ticket-doctor
```

Or run it straight from the source checkout:

```bash
python3 gorgias_ticket_doctor.py samples/sample.csv --as-of 2026-12-19
```

## Input

One ticket per row, as Gorgias exports it. The only
required column is `Ticket ID` or `Subject`; a file with
neither is rejected with exit 2. Optional columns the
checks use when present: `Status`, `Channel`, `Customer
Email`, `Assignee`, `Team`, `Created Date`, `Updated
Date`, `Closed Date`, `First Responded Date` (or `First
Response Time`), `Resolution Time`, `Satisfaction Score`
(or `CSAT`), `Tags`, `Priority`, `Messages Count`,
`Order ID` (or Shopify order fields), and `Snoozed
Until`. Extra columns are ignored, so a full export
works as-is. An optional column that is absent entirely
switches its checks off instead of flagging every row.

Header matching is case-insensitive, and underscores,
hyphens, and parentheses fold to spaces, so `Ticket ID`,
`ticket_id`, `TICKET-ID`, and `First Response Time
(minutes)` all match. A plain number under a minutes or
seconds header is read in that unit.

Statuses read as open, snoozed, or closed. Solved and
Resolved read as closed, Pending reads as open, and a
status like `Snoozed until 2026-12-22` reads as snoozed
with that wake-up date when the export has no separate
snoozed-until column. Priorities are Low, Normal, High,
and Urgent; Medium reads as Normal and Critical as
Urgent. Channels fold together by spelling: Live Chat
reads as chat, Messenger as facebook, and so on, so the
channel mix is not split by export wording.

First response and resolution values accept a timestamp
or a duration (plain hours, `02:30`, `2h 30m`). CSAT
accepts a 1 to 5 score, a fraction like `4/5`, a percent
like `80%`, and the words very satisfied through very
unsatisfied. Dates accept ISO 8601 with or without a
timezone and a few common export forms.

Staleness, snooze expiry, and first response targets are
judged as of now by default. `--as-of YYYY-MM-DD` pins
the audit date, which is how the bundled samples are run
below so their numbers never drift.

## Usage

```bash
# Audit a tickets export (exit 1 if any error is found)
python3 gorgias_ticket_doctor.py tickets-export.csv

# CI gate: fail on warnings too
python3 gorgias_ticket_doctor.py export.csv --strict

# A 7 day stale window instead of the default 14
python3 gorgias_ticket_doctor.py export.csv --stale-days 7

# Machine-readable findings for a fixing spreadsheet
python3 gorgias_ticket_doctor.py export.csv --format csv --out findings.csv
python3 gorgias_ticket_doctor.py export.csv --json

# Read from stdin
cat tickets.csv | python3 gorgias_ticket_doctor.py -
```

| Flag | Default | Meaning |
| --- | --- | --- |
| `csv_file` | required | Gorgias tickets CSV path, or `-` for stdin |
| `--format text\|json\|csv` | `text` | Report format; csv is one finding per row |
| `--json` | off | Shortcut for `--format json` |
| `--check` | off | CI gate: exit 1 when any error is found |
| `--strict` | off | Exit 1 on warnings as well as errors |
| `--fail-on error\|warning\|never` | `error` | Fail level; `--strict` and `--check` override it |
| `--first-response-hours HOURS` | `4` | First response target for open tickets |
| `--stale-days DAYS` | `14` | Days with no activity before an open or snoozed ticket is stale |
| `--dup-days DAYS` | `7` | Window for duplicate open tickets from one customer |
| `--urgent-days DAYS` | `1` | Days an urgent ticket may stay open |
| `--high-days DAYS` | `3` | Days a high priority ticket may stay open |
| `--many-messages N` | `20` | Messages on an open ticket before it is flagged; 0 switches it off |
| `--as-of YYYY-MM-DD` | now | Judge staleness, snoozes, and future dates as of this date |
| `--verbose` | off | Show every finding, not just examples |
| `--max-examples N` | `5` | Example findings per check code in text mode |
| `--out FILE` | stdout | Write the report to a file |

Exit codes: 0 clean at the fail level, 1 findings at or
above the fail level, 2 file or usage error (missing
file, or no Ticket ID or Subject column, so the file is
not a Gorgias tickets export).

## Example

Real output from the bundled messy sample
(`samples/sample.csv`, 32 data rows, one of them
malformed, so 31 tickets), excerpt:

```text
gorgias-ticket-doctor 1.0.0
Tickets: 31  Open: 19  Snoozed: 3  Closed: 8
Audit date: 2026-12-19 00:00  First response target: 4 hours  Stale limit: 14 days  Duplicate window: 7 days
Health score: 15/100
Errors: 23  Warnings: 18
Median first response: 1 hour across 28 tickets
CSAT: 3.86/5 from 7 of 8 closed tickets (87.5% response rate), 2 low
Order link: 1 of 9 order-related tickets have no order linked (11.1%)
Busiest agent: Ana Ruiz with 6 open tickets
Agent open load: median 6, busiest named agent is 1.00x the median

Status summary:
  open       19
  snoozed    3
  closed     8
  unknown    1
Channel mix:
  email          28 (90.3%)
  chat           2 (6.5%)
  instagram      1 (3.2%)
Priority summary:
  low        1
  normal     26
  high       2
  urgent     1
  unknown    1
Top tags:
  presales: 20
  order: 6
  refund: 3
  shipping: 3
  tracking: 2

Ticket hygiene by channel:
channel          tickets  open stale unassigned low CSAT
email                 28    17     2          2        2
chat                   2     2     0          0        0
instagram              1     0     0          0        0

Ticket hygiene by top tag:
top tag          tickets  open stale unassigned low CSAT
presales              20    12     0          0        0
order                  6     2     1          1        2
refund                 3     2     0          0        1
shipping               3     3     1          1        0
tracking               2     2     0          1        0

Open tickets per agent:
assignee          open errors warnings
Ana Ruiz             6      4        3
Sara Kim             6      3        2
Tom Reed             6      7        1
(unassigned)         1      2        0

Per-ticket health table (riskiest first):
ticket   subject                  status   priority channel    assignee       errors warnings score risk
113      Future ticket from the e open     normal   email      Tom Reed            3        0    30 HIGH
117      Closed before it was cre closed   normal   email      Sara Kim            2        1    23 HIGH
102      Cannot find my tracking  open     normal   email      (unassigned)        2        0    20 HIGH
```

Every finding then prints grouped by code, with the
ticket id and what is wrong. The sample exits 1. Its 23
errors and 18 warnings cover nearly every check in the
tool: an unassigned open ticket nobody replied to, an
urgent ticket open too long, a snoozed ticket past its
snooze, the same refund filed twice, an open ticket
carrying a closed date, a closed date before the created
date, empty and placeholder subjects, missing and
invalid customer emails, invalid status, priority, CSAT,
messages count and dates, future dates, a duplicate and
an empty ticket id, and a malformed row, plus warnings
for stale open and snoozed tickets, slow first response,
high priority waiting, low CSAT, reopened smells, a tag
spelled two ways, a missing order link, and a 31 message
thread still open.

The other bundled samples:

* `samples/clean.csv`: 8 tickets, 0 errors, 0 warnings,
  health 100/100, exit 0. It covers email, chat,
  Instagram, and help center channels, a snoozed ticket
  with a future wake-up date, closed tickets with CSAT,
  and order-related tickets with orders linked.
* `samples/warnings-only.csv`: 11 tickets, 0 errors,
  10 warnings (a stale open ticket, a slow first
  response, low CSAT on a closed ticket, a closed ticket
  with no closed date, a reopened smell, a tag case
  variant, a missing order link, a long open thread, a
  stale snoozed ticket, and a missing priority), health
  82/100, exit 0 by default and exit 1 with `--strict`.

## What it checks

Errors:

* `unassigned-open`: open with no assignee. Nobody owns it.
* `no-first-response`: open, no first response, and past
  the `--first-response-hours` target (default 4).
* `closed-no-first-response`: closed with no first
  response, so it was closed without anyone replying.
* `urgent-open-too-long`: urgent and open more than
  `--urgent-days` (default 1).
* `snooze-expired`: snoozed until a date that has passed
  and still snoozed, so it never woke up.
* `open-with-closed-date`: open or snoozed but carrying a
  closed date, so open and closed reports both claim it.
* `date-contradiction`: first response, updated, or
  closed date before the created date, or a first
  response after the closed date.
* `duplicate-open-ticket`: same customer, same or
  near-same subject (Re: prefixes and small wording
  changes included), both still not closed, within
  `--dup-days` (default 7).
* `missing-customer-email`, `invalid-customer-email`: no
  email on an email ticket, or an email with no usable
  domain. On chat and social channels a missing email is
  a warning instead, because those customers are
  identified by a handle.
* `empty-subject`: an empty subject or a bare placeholder
  such as No subject. A warning on chat and social
  channels, an error elsewhere.
* `missing-status`, `invalid-status`,
  `invalid-priority`: no status, a status that is not
  open, snoozed, or closed, or a priority outside Low,
  Normal, High, and Urgent.
* `invalid-timestamp`, `future-timestamp`: a created,
  updated, closed, snoozed-until, or first response date
  that does not parse, or a created, updated, closed, or
  first response date after the audit date. A future
  snoozed-until date is a plan, never flagged.
* `invalid-count`, `invalid-csat`: a messages count that
  is not a non-negative whole number, or a satisfaction
  score that is not a 1 to 5 score, a percent, or a
  satisfied or unsatisfied word.
* `empty-ticket-id`, `duplicate-ticket-id`: a row with no
  id, reported by row number, or the same id exported
  twice.
* `malformed-row`: more or fewer cells than the header,
  the sign of an unquoted comma shifting the columns. The
  row is skipped and reported.

Warnings:

* `stale-open`: open with no activity (updated date, or
  created date when there is none) for more than
  `--stale-days` (default 14).
* `slow-first-response`: first response came after the
  target, whenever it happened.
* `high-priority-stale`: high priority and open more
  than `--high-days` (default 3).
* `stale-snoozed`: snoozed with no activity for more than
  the stale limit and no future wake-up date in the
  export, so it may be snoozed forever.
* `unassigned-snoozed`, `closed-no-assignee`: nobody
  owns the snoozed ticket when it wakes, or nobody owned
  the closed fix.
* `closed-no-closed-date`: closed with no closed date,
  so resolution time cannot be measured.
* `reopened-smell`: updated after the closed date while
  still reading closed, so the customer may have replied
  after closure.
* `low-csat-closed`: closed with a CSAT score of 2 or
  below. The customer left unhappy and needs a follow-up.
* `csat-before-close`: a satisfaction score on a ticket
  that is not closed yet, so the survey fired early.
* `many-messages-open`: open with at least
  `--many-messages` messages (default 20), so the
  conversation is going in circles.
* `closed-no-messages`: closed with 0 messages, so it
  was closed without any conversation.
* `missing-order-link`: tagged with an order-related tag
  (refund, return, shipping, tracking, where is my order,
  and similar) but no order id in the export, so the
  agent cannot see the order from the ticket. Only
  judged when the export carries an order column.
* `tag-case-variant`: a tag spelled with different case
  than the export majority, which splits tag views. Only
  the minority spelling is flagged, once per ticket
  carrying it.
* `duplicate-tag`: the same tag twice on one ticket.
* `missing-channel`, `unknown-channel`: no channel, so
  the ticket is missing from the channel mix, or a
  channel spelling the tool does not recognise.
* `missing-priority`, `missing-created-date`: a
  not-closed ticket that cannot be sorted against the
  queue, or a ticket whose age cannot be judged.
* `resolution-time-mismatch`, `invalid-duration`: a
  resolution time that disagrees with created to closed,
  or one that is not a readable duration.

The summary also prints open, snoozed, and closed
counts, median first response, CSAT average with
response rate over closed tickets and the low count, the
share of order-related tickets with no order linked, the
busiest agent, agent open-load balance (median load and
how many times the median the busiest named agent
carries, flagged imbalanced at 2x or more with at least
three agents and five open tickets), status, channel mix
with shares, and priority breakdowns, top tags, an open
tickets per agent table, a per-ticket health table
ranked riskiest first (risk score 10 per error and 3 per
warning; HIGH at 20 or more, MEDIUM at 6 or more), and
findings by code.

When the export includes a channel or tags column, the
summary also shows ticket counts by channel and by the
five most frequent tags. The JSON keys are
`by_channel_hygiene` and `by_tag_hygiene`, respectively.
Each table counts open tickets, stale or unassigned
open and snoozed tickets, and closed tickets with low
CSAT. A ticket can count towards several tags but only
once per tag. These counts use the same findings and
stale threshold as the rest of the report.

## Health score

```text
health = max(0, 100 - (100 * errors + 20 * warnings) // tickets)
```

One error per ticket scores 0. A clean file scores 100.
The score is a triage number for comparing exports over
time, not a grade.

## Judgment calls

* Chat and social customers are identified by a handle,
  so a missing email or an empty subject there is a
  warning, not an error. On email both are errors,
  because nobody can be replied to or triaged.
* Duplicate detection covers not-closed tickets only and
  reads near-same subjects as the same request: Re:
  prefixes are dropped and a word overlap of 0.8 or more
  counts. A closed original plus a fresh open ticket is a
  customer coming back, not a duplicate.
* Tag case variants flag only the minority spelling.
  Flagging every ticket carrying either spelling would
  bury the one row that needs renaming. On a tie the
  first spelling seen is the usual one.
* CSAT words read as very satisfied 5, satisfied 4,
  neutral 3, unsatisfied 2, very unsatisfied 1, and a
  bare number above 5 up to 100 reads as a percent. The
  average and response rate are measured over closed
  tickets only, because that is when the survey fires.
* A resolution timestamp never fills in a missing closed
  date. It is kept for the mismatch check only, because
  filling it in would hide the missing date.
* Agent load imbalance is a summary line, not a finding.
  One busy agent can be a rota choice; the report shows
  the ratio and leaves the call to a human.
* Thresholds are strict: exactly 14 days idle is not
  stale, exactly at the first response target is not
  late. All thresholds are flags.
* Optional columns that are absent entirely switch their
  checks off: no CSAT column means no CSAT findings, and
  likewise for assignee, channel, tags, messages, order
  id, and the rest.
* The audit date defaults to now, and `--as-of` pins it,
  so a scheduled export can be re-audited later with the
  same answer.

## Development

```bash
python3 -m unittest discover -s tests
```

136 tests, zero dependencies. Samples live in `samples/`
and are covered by the test suite, so the numbers in
this README cannot drift silently.

## License

MIT. Copyright (c) 2026 Amir Hussain.
