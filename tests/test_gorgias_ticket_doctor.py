"""Tests for gorgias_ticket_doctor."""

import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import gorgias_ticket_doctor as doctor

AS_OF = datetime(2026, 12, 19, tzinfo=timezone.utc)
SAMPLES = os.path.join(os.path.dirname(__file__), "..", "samples")

HEADER = ("Ticket ID,Subject,Status,Channel,Customer Email,"
          "Assignee,Created Date,Updated Date,Closed Date,"
          "First Responded Date,Resolution Time,"
          "Satisfaction Score,Tags,Priority,Messages Count,"
          "Order ID,Snoozed Until")
ORDER = ["id", "subject", "status", "channel", "email",
         "assignee", "created", "updated", "closed",
         "first", "resolution", "csat", "tags", "priority",
         "messages", "order", "snoozed"]


def make_row(**overrides):
    row = {
        "id": "1", "subject": "Question about sizing",
        "status": "Open", "channel": "Email",
        "email": "maya@acme.com", "assignee": "Sara Kim",
        "created": "2026-12-18 09:00",
        "updated": "2026-12-18 10:00", "closed": "",
        "first": "2026-12-18 10:00", "resolution": "",
        "csat": "", "tags": "presales", "priority": "Normal",
        "messages": "2", "order": "", "snoozed": "",
    }
    row.update(overrides)
    cells = []
    for key in ORDER:
        value = str(row[key])
        if "," in value:
            value = '"%s"' % value
        cells.append(value)
    return ",".join(cells)


def audit_text(text, **opt_overrides):
    opts = doctor.default_opts()
    opts.update(opt_overrides)
    tickets, findings = doctor.parse_csv_text(text, AS_OF)
    findings.extend(doctor.audit(tickets, AS_OF, opts))
    return tickets, findings


def audit_rows(rows, **opt_overrides):
    return audit_text(HEADER + "\n" + "\n".join(rows) + "\n",
                      **opt_overrides)


def codes(findings):
    return [item.code for item in findings]


class TestParsingHelpers(unittest.TestCase):
    def test_parse_timestamp_iso_z(self):
        parsed = doctor.parse_timestamp("2026-12-18T09:30:00Z")
        self.assertEqual(parsed.hour, 9)
        self.assertEqual(parsed.tzinfo, timezone.utc)

    def test_parse_timestamp_space_form(self):
        parsed = doctor.parse_timestamp("2026-12-18 09:30")
        self.assertEqual((parsed.day, parsed.minute), (18, 30))

    def test_parse_timestamp_date_only(self):
        self.assertEqual(
            doctor.parse_timestamp("2026-12-18").hour, 0)

    def test_parse_timestamp_slash_forms(self):
        self.assertEqual(
            doctor.parse_timestamp("18/12/2026 09:30").day, 18)
        self.assertEqual(
            doctor.parse_timestamp("12/18/2026").day, 18)

    def test_parse_timestamp_month_name(self):
        parsed = doctor.parse_timestamp("18 Dec 2026 09:30")
        self.assertEqual((parsed.month, parsed.day), (12, 18))

    def test_parse_timestamp_invalid(self):
        self.assertIsNone(doctor.parse_timestamp("not-a-date"))
        self.assertIsNone(doctor.parse_timestamp(""))
        self.assertIsNone(doctor.parse_timestamp(None))

    def test_parse_duration_plain_hours(self):
        self.assertEqual(doctor.parse_duration_hours("2.5"), 2.5)

    def test_parse_duration_plain_minutes(self):
        self.assertEqual(
            doctor.parse_duration_hours("90", "minutes"), 1.5)

    def test_parse_duration_plain_seconds(self):
        self.assertEqual(
            doctor.parse_duration_hours("3600", "seconds"), 1.0)

    def test_parse_duration_clock(self):
        self.assertEqual(doctor.parse_duration_hours("02:30"), 2.5)

    def test_parse_duration_units(self):
        self.assertEqual(
            doctor.parse_duration_hours("1d 2h 30m"), 26.5)
        self.assertEqual(doctor.parse_duration_hours("45m"), 0.75)

    def test_parse_duration_invalid(self):
        self.assertIsNone(doctor.parse_duration_hours("soon"))
        self.assertIsNone(doctor.parse_duration_hours(""))

    def test_parse_count(self):
        self.assertEqual(doctor.parse_count("3"), (3, True))
        self.assertEqual(doctor.parse_count("1,000"), (1000, True))
        self.assertEqual(doctor.parse_count("12.0"), (12, True))
        self.assertEqual(doctor.parse_count(""), (None, True))

    def test_parse_count_invalid(self):
        self.assertEqual(doctor.parse_count("many"), (None, False))
        self.assertEqual(doctor.parse_count("-1"), (None, False))
        self.assertEqual(doctor.parse_count("1.5"), (None, False))

    def test_parse_csat_numbers(self):
        self.assertEqual(doctor.parse_csat("5"), (5.0, True))
        self.assertEqual(doctor.parse_csat("1"), (1.0, True))
        self.assertEqual(doctor.parse_csat(""), (None, True))

    def test_parse_csat_fraction_and_percent(self):
        self.assertEqual(doctor.parse_csat("4/5"), (4.0, True))
        self.assertEqual(doctor.parse_csat("80%"), (4.0, True))
        self.assertEqual(doctor.parse_csat("80"), (4.0, True))

    def test_parse_csat_words(self):
        self.assertEqual(
            doctor.parse_csat("Very satisfied"), (5.0, True))
        self.assertEqual(doctor.parse_csat("satisfied"), (4.0, True))
        self.assertEqual(doctor.parse_csat("neutral"), (3.0, True))
        self.assertEqual(
            doctor.parse_csat("unsatisfied"), (2.0, True))
        self.assertEqual(
            doctor.parse_csat("very unsatisfied"), (1.0, True))

    def test_parse_csat_invalid(self):
        self.assertEqual(doctor.parse_csat("banana"), (None, False))
        self.assertEqual(doctor.parse_csat("0"), (None, False))
        self.assertEqual(doctor.parse_csat("101"), (None, False))

    def test_parse_tags_separators(self):
        self.assertEqual(doctor.parse_tags("refund,order"),
                         ["refund", "order"])
        self.assertEqual(doctor.parse_tags("refund; order"),
                         ["refund", "order"])
        self.assertEqual(doctor.parse_tags("refund|order"),
                         ["refund", "order"])
        self.assertEqual(doctor.parse_tags(""), [])

    def test_normalize_subject_re_prefix(self):
        self.assertEqual(
            doctor.normalize_subject("Re: Refund for order 4821!"),
            doctor.normalize_subject("refund-for-order-4821"))

    def test_subjects_similar_exact(self):
        self.assertTrue(doctor.subjects_similar(
            "Refund request for order 4821",
            "REFUND REQUEST FOR ORDER 4821!"))

    def test_subjects_similar_near(self):
        self.assertTrue(doctor.subjects_similar(
            "Refund request for order 4821",
            "Re: Refund request for order 4821 please"))

    def test_subjects_not_similar(self):
        self.assertFalse(doctor.subjects_similar(
            "Refund request for order 4821",
            "Where is my parcel today"))
        self.assertFalse(doctor.subjects_similar("Hi", "Hello"))
        self.assertFalse(doctor.subjects_similar("", ""))

    def test_placeholder_subject(self):
        self.assertTrue(doctor.is_placeholder_subject(""))
        self.assertTrue(doctor.is_placeholder_subject("No subject"))
        self.assertTrue(doctor.is_placeholder_subject("N/A"))
        self.assertFalse(
            doctor.is_placeholder_subject("Refund please"))

    def test_normalize_status_aliases(self):
        self.assertEqual(doctor.normalize_status("Open"), "open")
        self.assertEqual(doctor.normalize_status("Solved"), "closed")
        self.assertEqual(
            doctor.normalize_status("Resolved"), "closed")
        self.assertEqual(doctor.normalize_status("Pending"), "open")
        self.assertEqual(
            doctor.normalize_status("Snoozed until 2026-12-22"),
            "snoozed")
        self.assertEqual(doctor.normalize_status("Banana"), "banana")
        self.assertEqual(doctor.normalize_status(""), "")

    def test_snooze_hint_date(self):
        parsed = doctor.snooze_hint_date(
            "Snoozed until 2026-12-22")
        self.assertEqual(parsed.day, 22)
        self.assertIsNone(doctor.snooze_hint_date("Snoozed"))

    def test_normalize_priority_aliases(self):
        self.assertEqual(doctor.normalize_priority("Medium"),
                         "normal")
        self.assertEqual(doctor.normalize_priority("Critical"),
                         "urgent")
        self.assertEqual(doctor.normalize_priority("High"), "high")

    def test_normalize_channel_aliases(self):
        self.assertEqual(doctor.normalize_channel("Live Chat"),
                         "chat")
        self.assertEqual(doctor.normalize_channel("Messenger"),
                         "facebook")
        self.assertEqual(doctor.normalize_channel("E-mail"),
                         "email")
        self.assertEqual(doctor.normalize_channel("Carrier Pigeon"),
                         "carrier pigeon")

    def test_email_is_valid(self):
        self.assertTrue(doctor.email_is_valid("maya@acme.com"))
        self.assertFalse(doctor.email_is_valid("not-an-email"))
        self.assertFalse(doctor.email_is_valid("maya@acme"))
        self.assertFalse(doctor.email_is_valid("@acme.com"))
        self.assertFalse(doctor.email_is_valid("a b@acme.com"))

    def test_normalize_header(self):
        self.assertEqual(doctor.normalize_header("Ticket_ID"),
                         "ticket id")
        self.assertEqual(
            doctor.normalize_header("First Response Time (minutes)"),
            "first response time minutes")

    def test_format_hours(self):
        self.assertEqual(doctor.format_hours(1), "1 hour")
        self.assertEqual(doctor.format_hours(2.5),
                         "2 hours 30 minutes")
        self.assertEqual(doctor.format_hours(0.5), "30 minutes")

    def test_order_related_tags(self):
        ticket = {"tags": ["Refund", "presales", "wrong-item"]}
        self.assertEqual(doctor.order_related_tags(ticket),
                         ["Refund", "wrong-item"])


class TestHeaderAliases(unittest.TestCase):
    def test_snake_case_headers(self):
        text = ("ticket_id,subject,status,channel,"
                "customer_email,assignee,created_date\n"
                "1,Hello there,Open,Email,maya@acme.com,"
                "Sara Kim,2026-12-18 09:00\n")
        tickets, findings = audit_text(text)
        self.assertEqual(len(tickets), 1)
        self.assertEqual(findings, [])

    def test_alternate_header_names(self):
        text = ("ID,Title,Ticket Status,Source,Email,Agent,"
                "Created At,CSAT,Shopify Order ID\n"
                "1,Hello there,Closed,Email,maya@acme.com,"
                "Sara Kim,2026-12-18 09:00,5,#100\n")
        tickets, _ = audit_text(text)
        self.assertEqual(tickets[0]["status"], "closed")
        self.assertEqual(tickets[0]["csat_score"], 5.0)
        self.assertEqual(tickets[0]["order_id"], "#100")

    def test_subject_only_header_works(self):
        text = "Subject,Status\nHello there,Open\n"
        tickets, findings = audit_text(text)
        self.assertEqual(tickets[0]["id"], "row 2")
        self.assertEqual(findings, [])

    def test_no_id_or_subject_rejected(self):
        with self.assertRaises(ValueError):
            doctor.parse_csv_text("Foo,Bar\n1,2\n", AS_OF)

    def test_empty_input_rejected(self):
        with self.assertRaises(ValueError):
            doctor.parse_csv_text("", AS_OF)

    def test_bom_header(self):
        text = "\ufeffTicket ID,Subject\n1,Hello there\n"
        tickets, _ = audit_text(text)
        self.assertEqual(len(tickets), 1)

    def test_extra_columns_ignored(self):
        text = ("Ticket ID,Subject,Internal Note\n"
                "1,Hello there,whatever\n")
        tickets, findings = audit_text(text)
        self.assertEqual(len(tickets), 1)
        self.assertEqual(findings, [])

    def test_absent_optional_columns_switch_checks_off(self):
        text = "Ticket ID,Subject\n1,Hello there\n"
        _, findings = audit_text(text)
        self.assertEqual(findings, [])

    def test_first_response_minutes_header(self):
        text = ("Ticket ID,Subject,Status,Created Date,"
                "First Response Time (minutes)\n"
                "1,Hello there,Open,2026-12-18 09:00,90\n")
        tickets, findings = audit_text(text)
        self.assertEqual(
            doctor.first_response_delay_hours(tickets[0]), 1.5)
        self.assertNotIn("slow-first-response", codes(findings))

    def test_first_response_duration_value(self):
        _, findings = audit_rows([make_row(first="2h 30m")])
        self.assertNotIn("slow-first-response", codes(findings))
        _, findings = audit_rows([make_row(first="8")])
        self.assertIn("slow-first-response", codes(findings))

    def test_malformed_row_reported_and_skipped(self):
        tickets, findings = audit_rows(
            [make_row(), "2,Too few,Open"])
        self.assertEqual(len(tickets), 1)
        self.assertIn("malformed-row", codes(findings))

    def test_blank_rows_skipped(self):
        tickets, findings = audit_text(
            HEADER + "\n" + make_row() + "\n\n")
        self.assertEqual(len(tickets), 1)
        self.assertEqual(findings, [])


class TestChecks(unittest.TestCase):
    def test_clean_row_has_no_findings(self):
        _, findings = audit_rows([make_row()])
        self.assertEqual(findings, [])

    def test_unassigned_open_is_error(self):
        _, findings = audit_rows([make_row(assignee="")])
        self.assertIn("unassigned-open", codes(findings))
        self.assertEqual(findings[0].severity, "error")

    def test_unassigned_snoozed_is_warning(self):
        _, findings = audit_rows([make_row(
            status="Snoozed", assignee="",
            snoozed="2026-12-22 09:00")])
        self.assertIn("unassigned-snoozed", codes(findings))

    def test_closed_no_assignee_warning(self):
        _, findings = audit_rows([make_row(
            status="Closed", assignee="",
            closed="2026-12-18 12:00")])
        self.assertIn("closed-no-assignee", codes(findings))

    def test_stale_open(self):
        _, findings = audit_rows([make_row(
            created="2026-11-20 09:00",
            updated="2026-11-21 09:00",
            first="2026-11-20 10:00")])
        self.assertIn("stale-open", codes(findings))

    def test_stale_boundary_exactly_limit_not_stale(self):
        _, findings = audit_rows([make_row(
            created="2026-12-04 09:00",
            updated="2026-12-05 00:00",
            first="2026-12-04 10:00")])
        self.assertNotIn("stale-open", codes(findings))

    def test_stale_uses_updated_not_created(self):
        _, findings = audit_rows([make_row(
            created="2026-11-01 09:00",
            updated="2026-12-18 09:00",
            first="2026-11-01 10:00")])
        self.assertNotIn("stale-open", codes(findings))

    def test_closed_no_closed_date(self):
        _, findings = audit_rows([make_row(status="Closed")])
        self.assertIn("closed-no-closed-date", codes(findings))

    def test_open_with_closed_date(self):
        _, findings = audit_rows([make_row(
            closed="2026-12-18 12:00")])
        self.assertIn("open-with-closed-date", codes(findings))

    def test_snoozed_with_closed_date(self):
        _, findings = audit_rows([make_row(
            status="Snoozed", closed="2026-12-18 12:00",
            snoozed="2026-12-22 09:00")])
        self.assertIn("open-with-closed-date", codes(findings))

    def test_closed_before_created(self):
        _, findings = audit_rows([make_row(
            status="Closed", closed="2026-12-17 09:00",
            updated="2026-12-18 10:00")])
        self.assertIn("date-contradiction", codes(findings))

    def test_updated_before_created(self):
        _, findings = audit_rows([make_row(
            updated="2026-12-17 09:00")])
        self.assertIn("date-contradiction", codes(findings))

    def test_first_response_before_created(self):
        _, findings = audit_rows([make_row(
            first="2026-12-18 08:00")])
        self.assertIn("date-contradiction", codes(findings))

    def test_first_response_after_closed(self):
        _, findings = audit_rows([make_row(
            status="Closed", closed="2026-12-18 09:30",
            updated="2026-12-18 09:30")])
        self.assertIn("date-contradiction", codes(findings))

    def test_no_first_response_past_target(self):
        _, findings = audit_rows([make_row(first="")])
        self.assertIn("no-first-response", codes(findings))

    def test_no_first_response_within_target_quiet(self):
        _, findings = audit_rows([make_row(
            created="2026-12-18 21:00",
            updated="2026-12-18 22:00", first="")])
        self.assertNotIn("no-first-response", codes(findings))

    def test_no_first_response_exactly_target_quiet(self):
        _, findings = audit_rows([make_row(
            created="2026-12-18 20:00",
            updated="2026-12-18 21:00", first="")])
        self.assertNotIn("no-first-response", codes(findings))

    def test_closed_no_first_response(self):
        _, findings = audit_rows([make_row(
            status="Closed", closed="2026-12-18 12:00",
            first="")])
        self.assertIn("closed-no-first-response", codes(findings))
        self.assertNotIn("no-first-response", codes(findings))

    def test_slow_first_response(self):
        _, findings = audit_rows([make_row(
            first="2026-12-18 17:00",
            updated="2026-12-18 17:00")])
        self.assertIn("slow-first-response", codes(findings))

    def test_first_response_at_target_not_slow(self):
        _, findings = audit_rows([make_row(
            first="2026-12-18 13:00",
            updated="2026-12-18 13:00")])
        self.assertNotIn("slow-first-response", codes(findings))

    def test_business_hours_same_day(self):
        window = doctor.parse_business_hours("MON-FRI", "09:30-17:00")
        for reply, hours, late in [
                ("09:30", 0, False), ("13:30", 4, False),
                ("13:31", 4 + 1 / 60, True), ("19:00", 7.5, True)]:
            with self.subTest(reply=reply):
                row = make_row(created="2026-12-18 07:00",
                               first="2026-12-18 " + reply)
                tickets, findings = audit_rows([row], business_hours=window)
                self.assertAlmostEqual(
                    doctor.first_response_delay_hours(tickets[0], window),
                    hours)
                self.assertEqual("slow-first-response" in codes(findings),
                                 late)

    def test_business_hours_unanswered(self):
        window = doctor.parse_business_hours("TUE-FRI", "09:00-17:00")
        for start, late in [("13:00", False), ("12:59", True)]:
            row = make_row(created="2026-12-18 " + start, updated="",
                           first="")
            _, findings = audit_rows([row], business_hours=window)
            self.assertEqual("no-first-response" in codes(findings), late)

    def test_business_hours_duration_in_local_export_time(self):
        window = doctor.parse_business_hours("FRI-FRI", "09:00-17:00")
        row = make_row(created="2026-12-18T16:30:00+05:00",
                       updated="", first="6h")
        tickets, findings = audit_rows([row], business_hours=window)
        self.assertNotIn("slow-first-response", codes(findings))
        self.assertEqual(doctor.first_response_delay_hours(
            tickets[0], window), 0.5)

    def test_business_hours_complete_weeks_and_reversed_dates(self):
        window = doctor.parse_business_hours("TUE-THU", "09:00-17:00")
        for start, end, hours in [
                ("2026-12-07 15:00", "2026-12-18 11:00", 48),
                ("2026-12-18 11:00", "2026-12-18 10:00", None)]:
            with self.subTest(start=start):
                row = make_row(created=start, updated="", first=end)
                tickets, findings = audit_rows([row], business_hours=window)
                summary = doctor.summarize(tickets, findings, window)
                self.assertEqual(summary["median_first_response_hours"],
                                 hours)
                self.assertEqual("date-contradiction" in codes(findings),
                                 hours is None)

    def test_low_csat_closed(self):
        _, findings = audit_rows([make_row(
            status="Closed", closed="2026-12-18 12:00",
            csat="2")])
        self.assertIn("low-csat-closed", codes(findings))

    def test_csat_three_closed_not_low(self):
        _, findings = audit_rows([make_row(
            status="Closed", closed="2026-12-18 12:00",
            csat="3")])
        self.assertNotIn("low-csat-closed", codes(findings))

    def test_csat_before_close(self):
        _, findings = audit_rows([make_row(csat="5")])
        self.assertIn("csat-before-close", codes(findings))

    def test_duplicate_open_exact_subject(self):
        _, findings = audit_rows([
            make_row(id="1",
                     subject="Refund request for order 4821"),
            make_row(id="2",
                     subject="REFUND REQUEST FOR ORDER 4821!"),
        ])
        self.assertIn("duplicate-open-ticket", codes(findings))

    def test_duplicate_open_near_subject(self):
        _, findings = audit_rows([
            make_row(id="1",
                     subject="Refund request for order 4821"),
            make_row(id="2", created="2026-12-18 12:00",
                     updated="2026-12-18 13:00",
                     first="2026-12-18 13:00",
                     subject="Re: Refund request for order "
                             "4821 please"),
        ])
        self.assertIn("duplicate-open-ticket", codes(findings))

    def test_duplicate_different_customer_quiet(self):
        _, findings = audit_rows([
            make_row(id="1",
                     subject="Refund request for order 4821"),
            make_row(id="2", email="omar@beta.com",
                     subject="Refund request for order 4821"),
        ])
        self.assertNotIn("duplicate-open-ticket", codes(findings))

    def test_duplicate_closed_original_quiet(self):
        _, findings = audit_rows([
            make_row(id="1", status="Closed",
                     closed="2026-12-18 12:00",
                     subject="Refund request for order 4821"),
            make_row(id="2",
                     subject="Refund request for order 4821"),
        ])
        self.assertNotIn("duplicate-open-ticket", codes(findings))

    def test_duplicate_outside_window_quiet(self):
        _, findings = audit_rows([
            make_row(id="1", created="2026-12-01 09:00",
                     updated="2026-12-18 09:00",
                     first="2026-12-01 10:00",
                     subject="Refund request for order 4821"),
            make_row(id="2",
                     subject="Refund request for order 4821"),
        ])
        self.assertNotIn("duplicate-open-ticket", codes(findings))

    def test_duplicate_window_configurable(self):
        rows = [
            make_row(id="1", created="2026-12-01 09:00",
                     updated="2026-12-18 09:00",
                     first="2026-12-01 10:00",
                     subject="Refund request for order 4821"),
            make_row(id="2",
                     subject="Refund request for order 4821"),
        ]
        _, findings = audit_rows(rows, dup_days=30)
        self.assertIn("duplicate-open-ticket", codes(findings))

    def test_snooze_expired(self):
        _, findings = audit_rows([make_row(
            status="Snoozed", snoozed="2026-12-15 09:00")])
        self.assertIn("snooze-expired", codes(findings))

    def test_snooze_future_quiet(self):
        _, findings = audit_rows([make_row(
            status="Snoozed", snoozed="2026-12-22 09:00")])
        self.assertEqual(findings, [])

    def test_snooze_status_text_date_used(self):
        _, findings = audit_rows([make_row(
            status="Snoozed until 2026-12-15")])
        self.assertIn("snooze-expired", codes(findings))

    def test_stale_snoozed(self):
        _, findings = audit_rows([make_row(
            status="Snoozed", created="2026-11-20 09:00",
            updated="2026-11-21 09:00",
            first="2026-11-20 10:00")])
        self.assertIn("stale-snoozed", codes(findings))

    def test_missing_email_email_channel_error(self):
        _, findings = audit_rows([make_row(email="")])
        match = [item for item in findings
                 if item.code == "missing-customer-email"]
        self.assertEqual(match[0].severity, "error")

    def test_missing_email_instagram_warning(self):
        _, findings = audit_rows([make_row(
            channel="Instagram", email="")])
        match = [item for item in findings
                 if item.code == "missing-customer-email"]
        self.assertEqual(match[0].severity, "warning")

    def test_invalid_email(self):
        _, findings = audit_rows([make_row(email="not-an-email")])
        self.assertIn("invalid-customer-email", codes(findings))

    def test_empty_subject_email_error(self):
        _, findings = audit_rows([make_row(subject="")])
        match = [item for item in findings
                 if item.code == "empty-subject"]
        self.assertEqual(match[0].severity, "error")

    def test_empty_subject_chat_warning(self):
        _, findings = audit_rows([make_row(
            channel="Chat", subject="")])
        match = [item for item in findings
                 if item.code == "empty-subject"]
        self.assertEqual(match[0].severity, "warning")

    def test_urgent_open_too_long(self):
        _, findings = audit_rows([make_row(
            priority="Urgent", created="2026-12-16 09:00",
            updated="2026-12-18 09:00",
            first="2026-12-16 10:00")])
        self.assertIn("urgent-open-too-long", codes(findings))

    def test_high_priority_stale(self):
        _, findings = audit_rows([make_row(
            priority="High", created="2026-12-13 09:00",
            updated="2026-12-18 09:00",
            first="2026-12-13 10:00")])
        self.assertIn("high-priority-stale", codes(findings))

    def test_high_priority_recent_quiet(self):
        _, findings = audit_rows([make_row(priority="High")])
        self.assertEqual(findings, [])

    def test_reopened_smell(self):
        _, findings = audit_rows([make_row(
            status="Closed", closed="2026-12-16 09:00",
            updated="2026-12-18 09:00", csat="4")])
        self.assertIn("reopened-smell", codes(findings))

    def test_tag_case_variant_minority_only(self):
        _, findings = audit_rows([
            make_row(id="1", tags="refund,order", order="#1"),
            make_row(id="2", email="omar@beta.com",
                     subject="Another question here",
                     tags="refund,order", order="#2"),
            make_row(id="3", email="priya@gamma.com",
                     subject="Third question here",
                     tags="Refund,order", order="#3"),
        ])
        matches = [item for item in findings
                   if item.code == "tag-case-variant"]
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0].ticket, "3")

    def test_tag_case_variant_tie_first_seen_wins(self):
        _, findings = audit_rows([
            make_row(id="1", tags="Refund,order", order="#1"),
            make_row(id="2", email="omar@beta.com",
                     subject="Another question here",
                     tags="refund,order", order="#2"),
        ])
        matches = [item for item in findings
                   if item.code == "tag-case-variant"]
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0].ticket, "2")

    def test_missing_channel_and_unknown_channel(self):
        _, findings = audit_rows([make_row(channel="")])
        self.assertIn("missing-channel", codes(findings))
        _, findings = audit_rows(
            [make_row(channel="Carrier Pigeon")])
        self.assertIn("unknown-channel", codes(findings))

    def test_many_messages_open(self):
        _, findings = audit_rows([make_row(messages="20")])
        self.assertIn("many-messages-open", codes(findings))
        _, findings = audit_rows([make_row(messages="19")])
        self.assertNotIn("many-messages-open", codes(findings))

    def test_many_messages_can_be_switched_off(self):
        _, findings = audit_rows([make_row(messages="99")],
                                 many_messages=0)
        self.assertNotIn("many-messages-open", codes(findings))

    def test_closed_no_messages(self):
        _, findings = audit_rows([make_row(
            status="Closed", closed="2026-12-18 12:00",
            messages="0")])
        self.assertIn("closed-no-messages", codes(findings))

    def test_missing_order_link(self):
        _, findings = audit_rows([make_row(tags="refund,order")])
        self.assertIn("missing-order-link", codes(findings))

    def test_order_linked_quiet(self):
        _, findings = audit_rows([make_row(
            tags="refund,order", order="#4821")])
        self.assertNotIn("missing-order-link", codes(findings))

    def test_missing_order_link_needs_order_column(self):
        text = ("Ticket ID,Subject,Status,Tags\n"
                "1,Refund please,Open,\"refund,order\"\n")
        _, findings = audit_text(text)
        self.assertNotIn("missing-order-link", codes(findings))

    def test_missing_priority_open(self):
        _, findings = audit_rows([make_row(priority="")])
        self.assertIn("missing-priority", codes(findings))

    def test_missing_created_date(self):
        _, findings = audit_rows([make_row(created="")])
        self.assertIn("missing-created-date", codes(findings))

    def test_invalid_status_and_missing_status(self):
        _, findings = audit_rows([make_row(status="Banana")])
        self.assertIn("invalid-status", codes(findings))
        _, findings = audit_rows([make_row(status="")])
        self.assertIn("missing-status", codes(findings))

    def test_invalid_priority(self):
        _, findings = audit_rows([make_row(priority="Whenever")])
        self.assertIn("invalid-priority", codes(findings))

    def test_invalid_timestamp_future_and_count_and_csat(self):
        _, findings = audit_rows([make_row(created="not-a-date")])
        self.assertIn("invalid-timestamp", codes(findings))
        _, findings = audit_rows([make_row(
            created="2026-12-25 09:00",
            updated="2026-12-25 10:00",
            first="2026-12-25 10:00")])
        self.assertIn("future-timestamp", codes(findings))
        _, findings = audit_rows([make_row(messages="many")])
        self.assertIn("invalid-count", codes(findings))
        _, findings = audit_rows([make_row(
            status="Closed", closed="2026-12-18 12:00",
            csat="banana")])
        self.assertIn("invalid-csat", codes(findings))

    def test_future_snooze_not_flagged(self):
        _, findings = audit_rows([make_row(
            status="Snoozed", snoozed="2027-01-01 09:00")])
        self.assertNotIn("future-timestamp", codes(findings))

    def test_empty_and_duplicate_ticket_id(self):
        _, findings = audit_rows([make_row(id="")])
        self.assertIn("empty-ticket-id", codes(findings))
        _, findings = audit_rows([
            make_row(id="1"),
            make_row(id="1", email="omar@beta.com",
                     subject="Another question here"),
        ])
        self.assertIn("duplicate-ticket-id", codes(findings))

    def test_duplicate_tag(self):
        _, findings = audit_rows([make_row(tags="presales,presales")])
        self.assertIn("duplicate-tag", codes(findings))

    def test_resolution_time_mismatch(self):
        _, findings = audit_rows([make_row(
            status="Closed", created="2026-12-10 09:00",
            updated="2026-12-13 09:00",
            closed="2026-12-13 09:00",
            first="2026-12-10 10:00", resolution="2")])
        self.assertIn("resolution-time-mismatch", codes(findings))

    def test_resolution_timestamp_does_not_fill_closed(self):
        _, findings = audit_rows([make_row(
            status="Closed", resolution="2026-12-18 12:00")])
        self.assertIn("closed-no-closed-date", codes(findings))

    def test_invalid_duration_warning(self):
        _, findings = audit_rows([make_row(resolution="soon")])
        self.assertIn("invalid-duration", codes(findings))


class TestSummaryAndRender(unittest.TestCase):
    def summary_for(self, rows, **opts):
        tickets, findings = audit_rows(rows, **opts)
        return doctor.summarize(tickets, findings), findings

    def test_health_score_formula(self):
        summary, _ = self.summary_for([
            make_row(id="1", assignee=""),
            make_row(id="2", email="omar@beta.com",
                     subject="Another question here",
                     priority=""),
        ])
        self.assertEqual(summary["errors"], 1)
        self.assertEqual(summary["warnings"], 1)
        self.assertEqual(summary["health_score"], 40)

    def test_clean_health_100(self):
        summary, _ = self.summary_for([make_row()])
        self.assertEqual(summary["health_score"], 100)

    def test_status_and_channel_counts(self):
        summary, _ = self.summary_for([
            make_row(id="1"),
            make_row(id="2", email="omar@beta.com",
                     subject="Another question here",
                     channel="Live Chat"),
            make_row(id="3", email="priya@gamma.com",
                     subject="Third question here",
                     status="Closed",
                     closed="2026-12-18 12:00", csat="5"),
        ])
        self.assertEqual(summary["status_counts"]["open"], 2)
        self.assertEqual(summary["status_counts"]["closed"], 1)
        self.assertEqual(summary["channel_counts"]["chat"], 1)
        self.assertEqual(summary["channel_counts"]["email"], 2)

    def test_median_first_response(self):
        summary, _ = self.summary_for([
            make_row(id="1", first="2026-12-18 10:00"),
            make_row(id="2", email="omar@beta.com",
                     subject="Another question here",
                     first="2026-12-18 12:00",
                     updated="2026-12-18 12:00"),
            make_row(id="3", email="priya@gamma.com",
                     subject="Third question here",
                     first="2026-12-18 11:00",
                     updated="2026-12-18 11:00"),
        ])
        self.assertEqual(
            summary["median_first_response_hours"], 2.0)
        self.assertEqual(summary["first_response_count"], 3)

    def test_csat_average_and_response_rate(self):
        summary, _ = self.summary_for([
            make_row(id="1", status="Closed",
                     closed="2026-12-18 12:00", csat="5"),
            make_row(id="2", email="omar@beta.com",
                     subject="Another question here",
                     status="Closed",
                     closed="2026-12-18 12:00", csat="1"),
            make_row(id="3", email="priya@gamma.com",
                     subject="Third question here",
                     status="Closed",
                     closed="2026-12-18 12:00", csat=""),
        ])
        self.assertEqual(summary["csat_average"], 3.0)
        self.assertEqual(summary["csat_responses"], 2)
        self.assertEqual(
            summary["csat_response_rate_percent"], 66.7)
        self.assertEqual(summary["csat_low_count"], 1)

    def test_missing_order_share(self):
        summary, _ = self.summary_for([
            make_row(id="1", tags="refund,order", order="#1"),
            make_row(id="2", email="omar@beta.com",
                     subject="Another question here",
                     tags="return,order"),
            make_row(id="3", email="priya@gamma.com",
                     subject="Third question here"),
        ])
        self.assertEqual(summary["order_related_tickets"], 2)
        self.assertEqual(summary["missing_order_link_count"], 1)
        self.assertEqual(
            summary["missing_order_link_share_percent"], 50.0)

    def test_agent_load_imbalance(self):
        rows = []
        for index in range(6):
            rows.append(make_row(
                id=str(index + 1),
                email="user%d@acme.com" % index,
                subject="Question number %d here" % index,
                assignee="Sara Kim"))
        rows.append(make_row(id="7", email="omar@beta.com",
                             subject="Another question here",
                             assignee="Tom Reed"))
        rows.append(make_row(id="8", email="priya@gamma.com",
                             subject="Third question here",
                             assignee="Ana Ruiz"))
        summary, _ = self.summary_for(rows)
        self.assertEqual(summary["busiest_agent"]["assignee"],
                         "Sara Kim")
        self.assertTrue(summary["agent_load_imbalanced"])
        self.assertEqual(summary["agent_load_ratio"], 6.0)

    def test_agent_load_balanced_not_imbalanced(self):
        summary, _ = self.summary_for([
            make_row(id="1", assignee="Sara Kim"),
            make_row(id="2", email="omar@beta.com",
                     subject="Another question here",
                     assignee="Tom Reed"),
            make_row(id="3", email="priya@gamma.com",
                     subject="Third question here",
                     assignee="Ana Ruiz"),
        ])
        self.assertFalse(summary["agent_load_imbalanced"])

    def test_per_ticket_risk_ranking(self):
        summary, _ = self.summary_for([
            make_row(id="1"),
            make_row(id="2", email="omar@beta.com",
                     subject="Another question here",
                     assignee="", first=""),
        ])
        self.assertEqual(summary["per_ticket"][0]["ticket"], "2")
        self.assertEqual(summary["per_ticket"][0]["risk"], "HIGH")

    def test_render_text_sections(self):
        tickets, findings = audit_rows([make_row(assignee="")])
        summary = doctor.summarize(tickets, findings)
        text = doctor.render_text(
            summary, findings, doctor.default_opts(), AS_OF)
        self.assertIn("gorgias-ticket-doctor 1.0.0", text)
        self.assertIn("Channel mix:", text)
        self.assertIn("Open tickets per agent:", text)
        self.assertIn("unassigned-open", text)

    def test_render_text_clean(self):
        tickets, findings = audit_rows([make_row()])
        summary = doctor.summarize(tickets, findings)
        text = doctor.render_text(
            summary, findings, doctor.default_opts(), AS_OF)
        self.assertIn("No findings. This export is clean.", text)

    def test_render_text_max_examples(self):
        rows = [make_row(id=str(index + 1),
                         email="user%d@acme.com" % index,
                         subject="Question number %d" % index,
                         priority="")
                for index in range(7)]
        tickets, findings = audit_rows(rows)
        summary = doctor.summarize(tickets, findings)
        opts = doctor.default_opts()
        text = doctor.render_text(summary, findings, opts, AS_OF)
        self.assertIn("... and 2 more (use --verbose)", text)
        opts["verbose"] = True
        text = doctor.render_text(summary, findings, opts, AS_OF)
        self.assertNotIn("more (use --verbose)", text)

    def test_render_json(self):
        tickets, findings = audit_rows([make_row(assignee="")])
        summary = doctor.summarize(tickets, findings)
        report = json.loads(
            doctor.render_json(summary, findings, AS_OF))
        self.assertEqual(report["tool"], "gorgias-ticket-doctor")
        self.assertEqual(report["summary"]["errors"], 1)
        self.assertEqual(report["findings"][0]["severity"],
                         "error")

    def test_render_csv(self):
        _, findings = audit_rows([make_row(assignee="")])
        text = doctor.render_csv(findings)
        lines = text.strip().split("\n")
        self.assertEqual(lines[0], "ticket,code,severity,message")
        self.assertIn("unassigned-open", text)

    def test_samples_headline_numbers(self):
        expected = {
            "sample.csv": (31, 23, 18, 15),
            "clean.csv": (8, 0, 0, 100),
            "warnings-only.csv": (11, 0, 10, 82),
        }
        for name, (count, errors, warnings, health) \
                in expected.items():
            tickets, findings = doctor.parse_csv(
                os.path.join(SAMPLES, name), AS_OF)
            findings.extend(doctor.audit(
                tickets, AS_OF, doctor.default_opts()))
            summary = doctor.summarize(tickets, findings)
            self.assertEqual(summary["tickets"], count, name)
            self.assertEqual(summary["errors"], errors, name)
            self.assertEqual(summary["warnings"], warnings, name)
            self.assertEqual(summary["health_score"], health, name)


class TestCli(unittest.TestCase):
    def run_cli(self, argv):
        stdout = io.StringIO()
        stderr = io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = doctor.main(argv)
        return code, stdout.getvalue(), stderr.getvalue()

    def sample(self, name):
        return os.path.join(SAMPLES, name)

    def test_sample_exit_1(self):
        code, out, _ = self.run_cli(
            [self.sample("sample.csv"), "--as-of", "2026-12-19"])
        self.assertEqual(code, 1)
        self.assertIn("Health score: 15/100", out)

    def test_clean_exit_0(self):
        code, out, _ = self.run_cli(
            [self.sample("clean.csv"), "--as-of", "2026-12-19"])
        self.assertEqual(code, 0)
        self.assertIn("Health score: 100/100", out)

    def test_warnings_only_default_and_strict(self):
        code, _, _ = self.run_cli(
            [self.sample("warnings-only.csv"),
             "--as-of", "2026-12-19"])
        self.assertEqual(code, 0)
        code, _, _ = self.run_cli(
            [self.sample("warnings-only.csv"),
             "--as-of", "2026-12-19", "--strict"])
        self.assertEqual(code, 1)

    def test_check_flag(self):
        code, _, _ = self.run_cli(
            [self.sample("sample.csv"), "--as-of", "2026-12-19",
             "--check"])
        self.assertEqual(code, 1)
        code, _, _ = self.run_cli(
            [self.sample("warnings-only.csv"),
             "--as-of", "2026-12-19", "--check"])
        self.assertEqual(code, 0)

    def test_fail_on_never_and_warning(self):
        code, _, _ = self.run_cli(
            [self.sample("sample.csv"), "--as-of", "2026-12-19",
             "--fail-on", "never"])
        self.assertEqual(code, 0)
        code, _, _ = self.run_cli(
            [self.sample("warnings-only.csv"),
             "--as-of", "2026-12-19", "--fail-on", "warning"])
        self.assertEqual(code, 1)

    def test_strict_overrides_fail_on_never(self):
        code, _, _ = self.run_cli(
            [self.sample("warnings-only.csv"),
             "--as-of", "2026-12-19", "--fail-on", "never",
             "--strict"])
        self.assertEqual(code, 1)

    def test_json_flag_and_format(self):
        code, out, _ = self.run_cli(
            [self.sample("clean.csv"), "--as-of", "2026-12-19",
             "--json"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["summary"]["tickets"], 8)
        code, out, _ = self.run_cli(
            [self.sample("sample.csv"), "--as-of", "2026-12-19",
             "--format", "csv"])
        self.assertEqual(code, 1)
        self.assertTrue(out.startswith(
            "ticket,code,severity,message"))

    def test_out_file(self):
        with tempfile.TemporaryDirectory() as folder:
            target = os.path.join(folder, "report.txt")
            code, out, _ = self.run_cli(
                [self.sample("clean.csv"), "--as-of",
                 "2026-12-19", "--out", target])
            self.assertEqual(code, 0)
            self.assertEqual(out, "")
            with open(target, encoding="utf-8") as handle:
                self.assertIn("Health score: 100/100",
                              handle.read())

    def test_missing_file_exit_2(self):
        code, _, err = self.run_cli(["no-such-file.csv"])
        self.assertEqual(code, 2)
        self.assertIn("cannot read", err)

    def test_bad_as_of_exit_2(self):
        code, _, err = self.run_cli(
            [self.sample("clean.csv"), "--as-of", "banana"])
        self.assertEqual(code, 2)
        self.assertIn("--as-of", err)

    def test_business_hours_weekend(self):
        row = make_row(created="2026-12-11 19:00",
                       first="2026-12-14 10:00")
        args = ["-", "--as-of", "2026-12-19", "--json", "--strict"]
        window = ["--business-hours", "MON-FRI", "09:00-17:00"]
        for flags, hours, expected in [([], 63, 1), (window, 1, 0)]:
            with self.subTest(flags=flags):
                original = sys.stdin
                sys.stdin = io.StringIO(HEADER + "\n" + row + "\n")
                try:
                    code, out, _ = self.run_cli(args + flags)
                finally:
                    sys.stdin = original
                self.assertEqual(code, expected)
                summary = json.loads(out)["summary"]
                self.assertEqual(summary["median_first_response_hours"],
                                 hours)
                self.assertEqual(summary["findings_by_code"].get(
                    "slow-first-response", 0), expected)

    def test_bad_business_hours_exit_2(self):
        for days, hours in [("MON-XYZ", "09:00-17:00"),
                            ("FRI-MON", "09:00-17:00"),
                            ("MON-FRI", "17:00-09:00"),
                            ("MON-FRI", "09:00-09:00"),
                            ("MON-FRI", "09:60-17:00"),
                            ("MON-FRI", "09:00-24:00"),
                            ("MON-FRI", "9-17")]:
            with self.subTest(days=days, hours=hours):
                code, out, err = self.run_cli(
                    ["-", "--business-hours", days, hours])
                self.assertEqual(code, 2)
                self.assertEqual(out, "")
                self.assertIn("--business-hours", err)

    def test_negative_threshold_exit_2(self):
        code, _, err = self.run_cli(
            [self.sample("clean.csv"), "--stale-days", "-1"])
        self.assertEqual(code, 2)
        self.assertIn("--stale-days", err)

    def test_not_a_gorgias_export_exit_2(self):
        with tempfile.TemporaryDirectory() as folder:
            target = os.path.join(folder, "bad.csv")
            with open(target, "w", encoding="utf-8") as handle:
                handle.write("Foo,Bar\n1,2\n")
            code, _, err = self.run_cli([target])
            self.assertEqual(code, 2)
            self.assertIn("no Ticket ID or Subject", err)

    def test_stdin(self):
        original = sys.stdin
        sys.stdin = io.StringIO(HEADER + "\n" + make_row() + "\n")
        try:
            code, out, _ = self.run_cli(
                ["-", "--as-of", "2026-12-19"])
        finally:
            sys.stdin = original
        self.assertEqual(code, 0)
        self.assertIn("Tickets: 1", out)

    def test_version(self):
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            with self.assertRaises(SystemExit) as caught:
                doctor.main(["--version"])
        self.assertEqual(caught.exception.code, 0)
        self.assertIn("gorgias-ticket-doctor 1.0.0",
                      stdout.getvalue())

    def test_threshold_flags_accepted(self):
        code, out, _ = self.run_cli(
            [self.sample("warnings-only.csv"),
             "--as-of", "2026-12-19", "--stale-days", "60",
             "--dup-days", "30", "--first-response-hours", "24",
             "--many-messages", "0", "--verbose",
             "--max-examples", "2"])
        self.assertEqual(code, 0)
        self.assertIn("Stale limit: 60 days", out)


if __name__ == "__main__":
    unittest.main()
