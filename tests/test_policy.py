import unittest
from policy import Authorization, review

SOURCE = "https://example.org/official/competitions"
AUTH = Authorization("fellowship-round-a", "Fellowship Round A",
                     "submission deadline", SOURCE, "2026-12-05T17:00:00+08:00", 3)
A = "Fellowship Round A submission deadline moved from 2026-12-05T17:00:00+08:00 to 2026-12-10T17:00:00+08:00."
B = "Fellowship Round B submission deadline moved from 2026-12-05T17:00:00+08:00 to 2026-12-11T17:00:00+08:00."

class PolicyTests(unittest.TestCase):
    def test_exact_round_only(self):
        result = review(AUTH, SOURCE, B + "\n" + A)
        self.assertEqual(result.reason, "eligible_for_semantic_review")
        self.assertEqual([e.line for e in result.evidence], [2])
        self.assertEqual(result.evidence[0].new.isoformat(), "2026-12-10T09:00:00+00:00")

    def test_wrong_round_and_field(self):
        self.assertEqual(review(AUTH, SOURCE, B).reason, "no_explicit_scoped_revision")
        self.assertEqual(review(AUTH, SOURCE, A.replace("submission deadline", "review date")).reason,
                         "no_explicit_scoped_revision")

    def test_conflicting_source_lines(self):
        result = review(AUTH, SOURCE, A + "\n" + A.replace("12-10T", "12-11T"))
        self.assertEqual((result.reason, result.evidence), ("conflicting_revisions", ()))

    def test_source_cannot_self_authorize(self):
        self.assertEqual(review(AUTH, "https://other.example.org", SOURCE + "\n" + A).reason,
                         "source_not_authorized")

    def test_stale_or_missing_timezone(self):
        self.assertEqual(review(AUTH, SOURCE, A.replace("12-05T", "12-06T")).reason,
                         "baseline_mismatch")
        self.assertEqual(review(AUTH, SOURCE, A.replace("+08:00", "")).reason,
                         "no_explicit_scoped_revision")

    def test_larger_or_negative_change_held(self):
        self.assertEqual(review(AUTH, SOURCE, A.replace("2026-12-10T", "2027-04-10T")).reason,
                         "out_of_scope_date_change")
        self.assertEqual(review(AUTH, SOURCE, A.replace("12-10T", "12-01T")).reason,
                         "out_of_scope_date_change")

if __name__ == "__main__":
    unittest.main()


class FieldAndTimezoneTests(unittest.TestCase):
    def test_same_instant_in_other_offset_does_not_write(self):
        line = A.replace("2026-12-10T17:00:00+08:00", "2026-12-05T09:00:00Z")
        self.assertEqual(review(AUTH, SOURCE, line).reason, "same_instant_no_revision")

    def test_mixed_fields_require_unambiguous_evidence(self):
        line = A + " This was the date of registration deadline."
        self.assertEqual(review(AUTH, SOURCE, line).reason, "ambiguous_field_ownership")
