import unittest

from d2d.ca_agent import build_prompt, parse_response
from d2d.ca_action_spec import ACTION_TYPES


class CAAgentPromptTests(unittest.TestCase):
    def test_parse_response_accepts_one_or_many_events(self):
        text = (
            '```json\n{"events": ['
            '{"action_type": "STOCK_SPLIT_REVERSE", "fields": {"direction": "forward"}},'
            '{"action_type": "BUYBACK_OR_TENDER", "fields": {"event_stage": "authorization"}}'
            ']}\n```'
        )
        events = parse_response(text)
        self.assertEqual([e["action_type"] for e in events],
                         ["STOCK_SPLIT_REVERSE", "BUYBACK_OR_TENDER"])

    def test_parse_response_drops_unknown_types_and_ticker_echo(self):
        text = '{"events": [{"action_type": "NOT_A_CA", "fields": {}}, {"action_type": "DELISTING", "fields": {"ticker": "X", "exchange": "Nasdaq"}}]}'
        events = parse_response(text)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["action_type"], "DELISTING")
        self.assertNotIn("ticker", events[0]["fields"])

    def test_prompt_is_ticker_date_only_and_lists_all_types(self):
        prompt = build_prompt("TEST", "2025-01-01", [{"form": "8-K", "filed": "2025-01-01",
                                                      "url": "https://www.sec.gov/x", "text": "doc"}])
        self.assertIn("Ticker: TEST", prompt)
        self.assertIn("Announcement date: 2025-01-01", prompt)
        for action in ACTION_TYPES:
            self.assertIn(action, prompt)
        self.assertNotIn("GSM", prompt)


if __name__ == "__main__":
    unittest.main()
