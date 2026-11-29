from hashlib import sha256
import unittest
from natural_dates import DateNormalizationError, normalize_notice
from policy import Authorization, review

LABEL = "Illustration Residency"
FIELD = "entry deadline"
PREFIX = f"{LABEL} {FIELD} moved from "
OLD = "December 5, 2026 at 5:00 PM UTC+08:00"
NEW = "10 Dec 2026 at 09:00 UTC"
AUTH = Authorization("illustration-residency", LABEL, FIELD, "synthetic-source",
                     "2026-12-05T09:00:00Z", 1)

def normalized(text, **kwargs):
    return normalize_notice(text, label=LABEL, field=FIELD, **kwargs)

class NaturalDateTests(unittest.TestCase):
    def test_converts_both_dates_with_explicit_offsets_without_changing_line_indices(self):
        text = "Issued by event administration.\r\n" + PREFIX + OLD + " to " + NEW + ".\r\n"
        result = normalized(text)
        self.assertEqual(result, "Issued by event administration.\r\n" + PREFIX
                         + "2026-12-05T17:00:00+08:00 to 2026-12-10T09:00:00Z.\r\n")
        decision = review(AUTH, "synthetic-source", result)
        self.assertEqual(decision.reason, "eligible_for_semantic_review")
        self.assertEqual(decision.evidence[0].line, 2)
        self.assertNotEqual(decision.digest, sha256(text.encode()).hexdigest())
        self.assertEqual(text.splitlines()[decision.evidence[0].line - 1], PREFIX + OLD + " to " + NEW + ".")

    def test_valid_weekday_mixed_iso_noninteger_zone_and_am(self):
        text = PREFIX + "2026-12-05T09:00:00Z to Thursday, December 10, 2026 at 12:10 AM GMT+0530."
        self.assertIn("2026-12-10T00:10:00+05:30", normalized(text))

    def test_legacy_iso_unchanged(self):
        text = PREFIX + "2026-12-05T09:00:00Z to 2026-12-10T17:00:00+08:00."
        self.assertEqual(normalized(text), text)

    def test_only_selected_label_and_field_are_normalized(self):
        unrelated = ("Other competition entry deadline moved from May 3 at 5 PM to May 4.\n"
                     "Illustration Residency registration deadline moved from 5 to 6.\n")
        self.assertEqual(normalized(unrelated), unrelated)

    def test_relative_date_requires_trusted_anchor_and_rolls_calendar(self):
        text = PREFIX + OLD + " to tomorrow at 09:00 UTC."
        with self.assertRaisesRegex(DateNormalizationError, "relative_date_requires"):
            normalized(text)
        self.assertIn("2027-01-01T09:00:00Z", normalized(text, source_date="2026-12-31"))
        with self.assertRaisesRegex(DateNormalizationError, "invalid_calendar"):
            normalized(text, source_date="2026-02-30")

    def test_ambiguities_and_invalid_values_are_not_guessed(self):
        for unsafe in ("12/10/2026 at 09:00 UTC", "December 10 at 09:00 UTC",
                       "December 10, 2026 at 9:00", "December 10, 2026 at 09:00 CST",
                       "December 10, 2026 at 09:00 UTC +08:00",
                       "December 10, 2026 at 09:00 UTC EST",
                       "December 10, 2026 at 09:00 UTC or Dec 11, 2026 at 09:00 UTC",
                       "2026-12-10T09:00:00Z.999", "2026-12-10T09:00:00+00:00:30",
                       "December 10, 2026 at 09:00 UTC or tomorrow at 09:00 UTC",
                       "Friday Dec 10, 2026 at 09:00 UTC",
                       "Feb 29, 2026 at 09:00 UTC", "Dec 10, 2026 at 23:00 PM UTC",
                       "Dec 10, 2026 at 10:00 +1475", "2026-12-10T09:00:00-00:00",
                       "next Wednesday at 09:00 UTC"):
            with self.subTest(value=unsafe), self.assertRaises(DateNormalizationError):
                normalized(PREFIX + OLD + " to " + unsafe + ".")

    def test_bad_scoped_line_cannot_hide_behind_valid_scoped_line(self):
        text = PREFIX + OLD + " to " + NEW + ".\n" + PREFIX + OLD + " to next Tuesday.\n"
        with self.assertRaises(DateNormalizationError):
            normalized(text)

    def test_conflicting_normalized_pairs_remain_in_policy(self):
        text = PREFIX + OLD + " to " + NEW + ".\n" + PREFIX + OLD + " to Dec 12, 2026 at 9:00 UTC."
        self.assertEqual(review(AUTH, "synthetic-source", normalized(text)).reason, "conflicting_revisions")
