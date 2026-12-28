"""Independent, offline date-column check of the archived vendor pages."""
from collections import Counter
from datetime import datetime
from html.parser import HTMLParser
import re


class Tables(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tables, self.visible = [], []
        self.table = self.row = self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == 'table':
            self.table = []
        elif self.table is not None:
            if tag == 'tr':
                self.row = []
            elif tag in ('td','th') and self.row is not None:
                self.cell = []

    def handle_data(self, data):
        self.visible.append(data)
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in ('td','th') and self.cell is not None:
            self.row.append(' '.join(''.join(self.cell).split()))
            self.cell = None
        elif tag == 'tr' and self.row is not None:
            self.table.append(self.row)
            self.row = None
        elif tag == 'table' and self.table is not None:
            self.tables.append(self.table)
            self.table = None


def review(markup, day, production):
    p = Tables()
    p.feed(markup)
    labels = {'Ex-Dividend Date':'ex_date','Record Date':'record_date','Pay Date':'pay_date'}
    dates = Counter()
    counts, errors = 0, []
    for grid in p.tables:
        if not grid or not set(labels) <= set(grid[0]) or not {'Cash Amount'} <= set(grid[0]):
            continue
        for row in grid[1:]:
            if len(row) != len(grid[0]):
                errors.append('row width')
                continue
            counts += 1
            for label,key in labels.items():
                val = row[grid[0].index(label)]
                if val in ('','—','–','-','N/A'):
                    continue
                try:
                    parsed = datetime.strptime(val,'%b %d, %Y').date()
                except ValueError:
                    errors.append('date: '+val)
                    continue
                if parsed == day:
                    dates[key]+=1
    explicit_empty = bool(re.search(r'no dividend history available for', ' '.join(p.visible), re.I))
    prod = Counter(k for row in production['matches'] for k in row['matched_roles'])
    assessable = production['ok'] and (counts > 0 or explicit_empty) and not errors
    return dict(independent_rows=counts,explicit_no_history=explicit_empty,
                compared=bool(assessable),matches=dict(dates),parse_errors=errors[:8],
                agreement=bool(assessable and dates==prod and counts==production['parsed_rows']))
