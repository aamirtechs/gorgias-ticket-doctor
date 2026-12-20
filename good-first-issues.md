# Good first issues

Seeded issues for new contributors. File each one on GitHub with
the `good first issue` and `help wanted` labels.

## 1. Add a second-file diff mode

Title: Add a diff mode comparing two tickets exports

Description: Add a `--diff OLD.csv` flag that compares two
exports by ticket id and reports tickets added, tickets
removed, and tickets whose status, assignee, priority, or
tags changed since the old export. A weekly queue cleanup
then answers "what got closed, what went stale, and what
did the cleanup actually fix" without a spreadsheet
VLOOKUP session. The normal audit of the new file still
runs.

Difficulty: Medium

Acceptance criteria: diffing the sample against the clean
file lists the added and removed ticket ids; a status or
assignee change on a shared id is reported with old and
new values; JSON gains a `diff` block; running without
`--diff` is byte-identical to today; tests cover added,
removed, changed and unchanged.

## 2. Break hygiene down by channel and by tag

Title: Report stale, unassigned and low CSAT counts per channel and tag

Description: The summary counts tickets by status, channel,
and priority, and counts stale, unassigned, and low CSAT
tickets overall, but not where they live, so one neglected
channel (Instagram DMs nobody owns) or one problem tag
(refunds closing unhappy) hides inside the total. Report
per channel and per top tag: tickets, open, stale,
unassigned, and low CSAT, in the text and JSON reports.
That is the table that decides which channel rota or tag
workflow to fix first.

Difficulty: Easy

Acceptance criteria: a fixture with two channels reports
the exact per-channel counts; files without the columns
report exactly as before; JSON gains `by_channel_hygiene`
and `by_tag_hygiene` blocks only when the columns exist;
tests cover the two-channel fixture and the absent
columns.

## 3. Accept business-hours first response targets

Title: Measure first response in business hours with a --business-hours flag

Description: First response is measured in clock hours,
so a ticket filed Friday night and answered Monday morning
reads as a slow first response even when the team hit its
target. Add a `--business-hours MON-FRI 09:00-17:00` style
flag that measures first response delay inside those hours
only. No timezone database and no network: the window is
plain local export time, like everything else in this
tool.

Difficulty: Medium

Acceptance criteria: a Friday evening ticket answered
Monday morning inside the window is not flagged slow; the
same ticket without the flag is flagged exactly as today;
a malformed window is reported with exit 2; README and
CHANGELOG note the flag; tests cover the weekend span, a
same-day ticket, and the malformed window.

## 4. Warn on repeat customers with repeat problems

Title: Flag customers with several low CSAT or reopened tickets

Description: The audit flags low CSAT and reopened smells
one ticket at a time, but not the customer behind them: a
shopper with three unhappy closures in a month is a churn
risk no single-ticket finding shows. Add a customer-level
warning when one customer email has at least three closed
tickets scoring CSAT 2 or below, or at least three
reopened smells, in the export, naming the customer and
the ticket ids.

Difficulty: Easy

Acceptance criteria: a fixture with three low CSAT
closures for one customer warns once at customer level
with the exact ticket ids; two stays quiet; the three
bundled samples report exactly as before unless a sample
crosses the threshold, in which case README numbers are
updated in the same change; tests cover the threshold
boundary and the absent CSAT column.
