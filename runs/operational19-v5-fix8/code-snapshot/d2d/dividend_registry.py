"""Read bounded, issuer-linked XLSX dividend history as supplemental evidence."""
from datetime import date, timedelta
from decimal import Decimal
from io import BytesIO
import posixpath
import re
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile

from .disclosure_evidence import currency_codes
from .textutil import parse_date


HEADERS = {
    'amount': {'amount', 'dividend amount', 'dividend per share', 'amount per share', 'cash dividend per share'},
    'announcement': {'announcement date', 'declaration date', 'declared date'},
    'ex_date': {'ex dividend date', 'ex date'},
    'record_date': {'record date', 'date of record'},
    'pay_date': {'payable date', 'payment date', 'pay date'},
    'currency': {'currency', 'dividend currency', 'payment currency'},
    'component': {'dividend type', 'dividend category', 'distribution type'},
}
IDENTITY = ('amount', 'announcement', 'ex_date', 'record_date', 'pay_date')
LABELS = {'regular': 'regular', 'ordinary': 'regular', 'special': 'special',
          'supplemental': 'supplemental', 'quarterly': 'quarterly', 'annual': 'annual', 'yearly': 'annual'}
NS = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
REL_NS = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
RATE = re.compile(
    r'(?:(?:USD|CAD|EUR|GBP|AUD|JPY|CHF|US\$|C\$|A\$|[\$€£])\s*)?'
    r'([0-9]{1,9}(?:\.[0-9]{1,10})?)'
    r'(?:\s*(?:USD|CAD|EUR|GBP|AUD|JPY|CHF|U\.?S\.? dollars?|Canadian dollars?))?', re.I)
DENOMINATION = re.compile(
    r'(?:USD|CAD|EUR|GBP|AUD|JPY|CHF|US\$|C\$|A\$|[€£]|U\.?\s*S\.? dollars?|'
    r'United States dollars?|Canadian dollars?|Australian dollars?)',re.I)


def _words(value):
    return ' '.join(re.findall(r'[a-z0-9]+', value.lower()))


def _category(value):
    words = _words(value).removesuffix(' dividend').removesuffix(' cash')
    return LABELS.get(words)


def _xml(book, path):
    raw = book.read(path)
    if b'<!' in raw or b'\0' in raw:
        raise ValueError('unsupported spreadsheet XML')
    return ET.fromstring(raw)


def _cells(row, shared):
    result = {}
    for cell in row:
        ref = cell.get('r', '')
        m = re.fullmatch(r'([A-Z]{1,3})([1-9][0-9]{0,6})', ref)
        if not m or m[2] != row.get('r') or m[1] in result:
            raise ValueError('invalid spreadsheet cell address')
        kind = cell.get('t', 'n')
        value = cell.findtext(f'{{{NS}}}v', '')
        if cell.find(f'{{{NS}}}f') is not None or kind not in ('n', 's', 'inlineStr', 'str'):
            value = ''
        elif kind == 's':
            if not re.fullmatch(r'[0-9]{1,6}', value):
                raise ValueError('invalid shared string index')
            value = shared[int(value)]
        elif kind == 'inlineStr':
            value = ''.join(t.text or '' for t in cell.iter(f'{{{NS}}}t'))
        result[m[1]] = {'cell': ref, 'value': value.strip(), 'kind': kind}
    return result


def _day(cell):
    value = cell['value']
    if cell['kind'] == 'n':
        if not re.fullmatch(r'[0-9]{5}', value):
            return None
        return (date(1899, 12, 30) + timedelta(days=int(value))).isoformat()
    if day := parse_date(value):
        return day.isoformat()
    return None


def _sheet_rows(root, name, shared):
    rows = root.findall(f'{{{NS}}}sheetData/{{{NS}}}row')
    if not rows:
        return []
    head = _cells(rows[0], shared)
    keys = _columns({col: cell['value'] for col,cell in head.items()})
    result = []
    for row in rows[1:]:
        if row.get('hidden') in ('1', 'true'):
            raise ValueError('hidden dividend registry row')
        cells = _cells(row, shared)
        fields = {key: cells[col] for key, col in keys.items() if col in cells and cells[col]['value']}
        if record := _record(name,int(row.get('r')),fields):
            result.append(record)
    return result


def _columns(headers):
    keys = {}
    for field, aliases in HEADERS.items():
        columns = [col for col,value in headers.items() if _words(value) in aliases]
        if len(columns) > 1:
            raise ValueError('duplicate dividend registry column')
        if columns:
            keys[field] = columns[0]
    if not set(IDENTITY) <= keys.keys():
        raise ValueError('unsupported dividend registry columns')
    if any(re.search(r'\b(?:class|security|isin|cusip|ticker|symbol)\b', value,re.I) for value in headers.values()):
        raise ValueError('security-specific rows need their own security binding')
    return keys


def _record(name, row, fields):
    if not set(IDENTITY) <= fields.keys():
        return None
    amount = fields['amount']['value']
    rate = RATE.fullmatch(amount)
    if not rate or Decimal(rate[1]) <= 0:
        return None
    identity = {key: _day(fields[key]) for key in IDENTITY if key != 'amount'}
    if None in identity.values():
        return None
    identity['amount'] = format(Decimal(rate[1]).normalize(),'f')
    labels = {label for label in (_category(fields.get('component', {}).get('value', '')), _category(name)) if label}
    categories = labels - {'quarterly', 'annual'}
    denomination = fields.get('currency',{}).get('value','')
    codes = currency_codes(amount)
    if DENOMINATION.fullmatch(denomination):
        codes |= currency_codes(denomination)
    return {'sheet':name,'row':row,'identity':identity,
            'cells':{key:{k:v for k,v in cell.items() if k!='kind'} for key,cell in fields.items()},
            'cadence':'quarterly' if 'quarterly' in labels and 'annual' not in labels else
                      'annual' if labels == {'annual'} else None,
            'components':sorted(categories),'currencies':sorted(codes)}


def html_registry_rows(parsed):
    """Extract explicit, cell-level terms from a simple, captioned issuer table."""
    if parsed['format']!='html' or not parsed['quality'].get('usable'):
        return []
    result = []
    for table in parsed['tables']:
        caption = table['caption']
        if (not table['closed'] or not re.fullmatch(
                r'(?:common (?:stock|share) )?(?:(?:cash|ordinary|regular|special|supplemental|quarterly|annual) )?'
                r'dividends?(?: history)?',
                _words(caption)) or not table['rows'] or table['row_count']>2000):
            continue
        header,*rows = table['rows']
        if not header['is_header']:
            continue
        cells_by_row = [header,*rows]
        if (any(row['grid_errors'] or row['carried_cells'] or (row is not header and row['is_header'])
                or any(c['nested'] or c['has_footnote'] or c['colspan']!=1 or c['rowspan']!=1
                       for c in row['cells']) for row in cells_by_row) or table['footnotes']):
            continue
        try:
            keys = _columns({c['column_start']:c['text'] for c in header['cells']})
        except ValueError:
            continue
        # An HTML table must identify the rate as per-share. Sheet captions
        # alone do not assign a payment currency or a regular/special category.
        if not any(c['column_start']==keys['amount'] and 'per share' in _words(c['text']) for c in header['cells']):
            continue
        for row in rows:
            cells = {c['column_start']:c for c in row['cells'] if c['span'] and c['quote']}
            fields = {key:{'value':cells[col]['quote'],'span':cells[col]['span'],'kind':'str'}
                      for key,col in keys.items() if col in cells}
            if record := _record('',row['index']+1,fields):
                record.pop('sheet')
                result.append({**record,'table':table['index'],'caption':caption})
    return result


def registry_rows(raw):
    """Accept ordinary workbook cells, with no formulas, external links or locale inference."""
    if len(raw) > 2_000_000 or not raw.startswith(b'PK\x03\x04'):
        raise ValueError('not a bounded XLSX document')
    try:
        with ZipFile(BytesIO(raw)) as book:
            files = book.infolist()
            if (len(files) > 100 or len({f.filename for f in files}) != len(files)
                    or sum(f.file_size for f in files) > 4_000_000
                    or any('externallink' in f.filename.lower() or f.filename.lower().endswith('.bin')
                           and 'printersettings/' not in f.filename.lower() for f in files)):
                raise ValueError('unsupported workbook package')
            workbook = _xml(book, 'xl/workbook.xml')
            props = workbook.find(f'{{{NS}}}workbookPr')
            if props is not None and props.get('date1904') not in (None, '0', 'false'):
                raise ValueError('unsupported spreadsheet date system')
            relations = {
                r.get('Id'): r.get('Target', '') for r in _xml(book, 'xl/_rels/workbook.xml.rels')
                if r.get('Type') == REL_NS + '/worksheet' and r.get('TargetMode', 'Internal') == 'Internal'
            }
            shared = ([''.join(t.text or '' for t in s.iter(f'{{{NS}}}t'))
                       for s in _xml(book, 'xl/sharedStrings.xml')]
                      if 'xl/sharedStrings.xml' in book.namelist() else [])
            sheets = workbook.findall(f'{{{NS}}}sheets/{{{NS}}}sheet')
            if not 1 <= len(sheets) <= 12:
                raise ValueError('unsupported number of dividend worksheets')
            result = []
            for sheet in sheets:
                name = sheet.get('name', '')
                if (sheet.get('state', 'visible') != 'visible' or not name or
                        re.search(r'\b(?:preferred|preference|depositary|class)\b', name, re.I)):
                    raise ValueError('unsupported dividend worksheet scope')
                target = relations[sheet.get(f'{{{REL_NS}}}id')]
                path = target.lstrip('/') if target.startswith('/') else posixpath.join('xl', target)
                if not re.fullmatch(r'xl/worksheets/[a-zA-Z0-9_.-]+\.xml', path):
                    raise ValueError('unsupported worksheet path')
                result.extend(_sheet_rows(_xml(book, path), name, shared))
            return result
    except (BadZipFile, ET.ParseError, KeyError, IndexError, RuntimeError, NotImplementedError) as exc:
        raise ValueError('unreadable dividend registry') from exc
