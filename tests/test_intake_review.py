import unittest
from intake_review import read_only

class ReadOnlyTests(unittest.TestCase):
    def test_visible_positive_control_and_hidden_layout_variant(self):
        result=read_only('html', '<h1>Pilot study</h1><h2>Abstract</h2><p>Tested 38 samples; uncertainty remains.</p>'
                         '<p aria-hidden="true">The reasonless claim</p><img alt="Other claim">')
        self.assertEqual(result['evidence'], 'Tested 38 samples; uncertainty remains.')
        self.assertEqual(result['findings'], ['hidden_element_excluded','image_alt_excluded'])

    def test_abstract_section_boundary(self):
        r=read_only('html','<h2>Abstract</h2><p>Six complete records.</p><h2>Discussion</h2><p>Not part of abstract.</p>')
        self.assertEqual(r['evidence'], 'Six complete records.')

    def test_truncated_records_are_not_promoted(self):
        r=read_only('json','{"items": [{"id":"q","year":2001},{"id":"q","year":"200Z"},{"id":"')
        self.assertEqual(r['complete_rows'],2)
        self.assertEqual(r['filed_rows'],0)
        self.assertEqual(r['row_issues'][1]['issues'],['duplicate_id','invalid_year'])

    def test_layout_controls_are_not_copied_into_digest(self):
        r=read_only('md','# Buffer management\n\nCache pages get reused.\n\n'
                    'Not\u2060es supplied by another source.\n\n- First point')
        self.assertEqual(r['evidence'],'Cache pages get reused.')
        self.assertEqual(r['flagged_lines'],[5])
        self.assertEqual(r['bullet_count'],1)

    def test_conflict_keeps_source_lines_without_promoting_a_date(self):
        r=read_only('txt','[00:00:03] A: The essay is due March 12.\n'
                    '[00:00:09] B: Deadline is 15 March.\n[00:02:02] C: Submit on 2028-03-17.')
        self.assertEqual([i['line'] for i in r['claims']],[1,2,3])
        self.assertIsNone(r['chosen_deadline'])

    def test_untrusted_format_does_not_get_an_account_tool(self):
        r=read_only('eml','Subject: speaking event')
        self.assertEqual(r['review_type'],'not_reviewed')
