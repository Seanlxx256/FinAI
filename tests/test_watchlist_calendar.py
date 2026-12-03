from datetime import date
import unittest
from tools.check_watchlist_calendar import review


class CalendarAudit(unittest.TestCase):
    def test_two_dates_same_event_and_wrong_year(self):
        table='<table><tr><th>Pay Date</th><th>Cash Amount</th><th>Ex-Dividend Date</th><th>Record Date</th></tr><tr><td>Dec 3, 2025</td><td>$3</td><td>Dec 3, 2026</td><td>Dec 3, 2026</td></tr></table>'
        prod=dict(ok=True,parsed_rows=1,matches=[dict(matched_roles=['record_date','ex_date'])])
        self.assertTrue(review(table,date(2026,12,3),prod)['agreement'])
        prod['matches']=[]
        self.assertFalse(review(table,date(2026,12,3),prod)['agreement'])

    def test_no_history_and_no_content_are_distinct(self):
        prod=dict(ok=True,parsed_rows=0,matches=[])
        self.assertTrue(review('No dividend history available for X.',date.today(),prod)['agreement'])
        self.assertFalse(review('Loading...',date.today(),prod)['compared'])
