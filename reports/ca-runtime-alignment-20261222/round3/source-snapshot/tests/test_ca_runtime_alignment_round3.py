import unittest
from unittest.mock import patch

from d2d.ca_runtime_reextract import repair_predictions_from_case
from d2d.ca_source_reextract import apply_source_reextract


class AlignmentRound3Tests(unittest.TestCase):
    def run_body(self, action, text, pred=None, day='2025-10-15'):
        case = {'action_type': action, 'ticker': 'TEST', 'documents': [{
            'url': 'https://www.sec.gov/Archives/example/exhibit991.htm',
            'sha256': 'a' * 64, 'publication_date': day,
        }]}
        with patch('d2d.ca_runtime_reextract.pinned_text', return_value=text):
            return repair_predictions_from_case(pred, case, 'cache',
                                                start='2025-10-15', cutoff='2025-10-15')

    def test_parent_pronoun_and_parenthesized_numbers(self):
        for text in (
            'Holders receive one share of Child common stock for every two shares of the Company’s common stock held on record date.',
            'Holders receive one (1) share of Child common stock for every two (2) shares of Parent common stock held on record date.',
        ):
            out, _ = apply_source_reextract({'action_type': 'DEMERGER_OR_SPIN_OFF', 'fields': {}}, text)
            self.assertEqual(out['fields']['stock_rate'], {'child': 1, 'parent': 2})

    def test_child_regular_way_symbol_not_parent_or_when_issued(self):
        text = ('Child common stock is expected to begin “regular way” trading on the NYSE on November 3, 2025 under the symbol “ Q ” . '
                'Parent shares trade under ticker symbol DD and when-issued shares use symbol Q WI.')
        out, _ = apply_source_reextract({'action_type': 'DEMERGER_OR_SPIN_OFF', 'fields': {}}, text)
        self.assertEqual(out['fields']['child_ticker'], 'Q')

    def test_executed_buyback_price_and_fraction_preserve_quotes(self):
        text = ('These actions resulted in the repurchase of 3.4 million common shares at an average price of approximately $3.45 per share. '
                'We have repurchased 8% of our shares outstanding.')
        pred = {'action_type': 'BUYBACK_OR_TENDER', 'fields': {'buyback_ratio': '8%', 'event_stage': 'execution'}}
        out, audit = self.run_body('BUYBACK_OR_TENDER', text, pred)
        self.assertEqual(out[0]['fields']['buyback_price'], '$3.45 per share')
        self.assertEqual(out[0]['fields']['buyback_ratio'], '0.08')
        self.assertIn('8%', out[0]['quotes']['buyback_ratio'])
        self.assertTrue(audit)
        self.assertEqual(pred['fields'], {'buyback_ratio': '8%', 'event_stage': 'execution'})

    def test_authorization_or_bond_terms_do_not_become_actual_buyback(self):
        for text in ('The board authorized repurchases up to 8% of common shares at $3.45 per share.',
                     'We have repurchased 8% of our bonds outstanding. Repurchased 3.4 million bonds at an average price of $3.45 per share.'):
            pred = {'action_type': 'BUYBACK_OR_TENDER', 'fields': {'event_stage': 'execution'}}
            out, audit = self.run_body('BUYBACK_OR_TENDER', text, pred)
            self.assertEqual(out[0]['fields'], pred['fields'])
            self.assertFalse(audit)

    def test_existing_actual_value_is_not_silently_overwritten(self):
        pred = {'action_type': 'BUYBACK_OR_TENDER', 'fields': {'buyback_price': '$4 per share', 'buyback_ratio': '0.1', 'event_stage': 'execution'}}
        out, audit = self.run_body('BUYBACK_OR_TENDER', 'We have repurchased 8% of our shares outstanding.', pred)
        self.assertEqual(out[0]['fields'], pred['fields'])
        self.assertFalse(audit)

    def test_new_authorization_does_not_inherit_previous_execution(self):
        text = ('The board authorized a new repurchase plan. Under the old program we have repurchased 8% of our shares outstanding. '
                'The repurchase of 3.4 million common shares at an average price of approximately $3.45 per share is complete.')
        for stage in ('authorization', None):
            pred = {'action_type': 'BUYBACK_OR_TENDER', 'fields': {'event_stage': stage}}
            out, audit = self.run_body('BUYBACK_OR_TENDER', text, pred)
            self.assertEqual(out[0]['fields'], pred['fields'])
            self.assertFalse(audit)

    def test_missing_prediction_recovers_only_current_regular_declaration(self):
        text = ('The Board declared a quarterly cash dividend of $0.35 per share, payable on November 15, 2025 '
                'to shareholders of record on November 1, 2025.')
        out, audit = self.run_body('REGULAR_CASH_DIVIDEND', text)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]['fields']['amount_per_share'], '0.35')
        self.assertEqual(audit[0]['function'], 'build_missed_prediction')
        self.assertNotIn('evidence_file', out[0]['regular_cash_recovery'])
        for bad in (text.replace('quarterly', 'special'), text.replace('2025', '2024'),
                    text + ' A special cash dividend of $2 per share was also declared.'):
            self.assertEqual(self.run_body('REGULAR_CASH_DIVIDEND', bad)[0], [])

    def test_missing_prediction_future_or_undated_body_is_never_read(self):
        for day in ('2025-10-16', None):
            case = {'action_type': 'REGULAR_CASH_DIVIDEND', 'ticker': 'TEST', 'documents': [{
                'url': 'https://www.sec.gov/ex.htm', 'sha256': 'b' * 64, 'publication_date': day}]}
            with patch('d2d.ca_runtime_reextract.pinned_text') as reader:
                out, _ = repair_predictions_from_case(None, case, 'cache', start='2025-10-15', cutoff='2025-10-15')
                self.assertEqual(out, [])
                reader.assert_not_called()


if __name__ == '__main__':
    unittest.main()
