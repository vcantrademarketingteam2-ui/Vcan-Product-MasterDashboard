#!/usr/bin/env python3
"""
convert_promo.py — Parse promotion plan xlsx files into src/promo_data.js
Usage: python convert_promo.py
Reads every year folder (FIRST_YEAR .. next year) under Y:\\MARKETING\\Promotion Plan ทุกห้าง\\
Writes to src/promo_data.js
"""
import calendar
import json
import argparse
import re
from datetime import datetime
from pathlib import Path
import openpyxl

PROMO_ROOT = Path(r'Y:\MARKETING\Promotion Plan ทุกห้าง')
FIRST_YEAR = 2026  # CONFIG file names carry this year; later folders swap it (2027, 2028, ...)


def year_files(cfg):
    """(year, path) for FIRST_YEAR plus every later year folder up to next year that holds
    the store's file. Later years swap the year in the name and collapse double spaces
    (Boots 'promotion  2026' vs 'promotion 2027')."""
    out = [(FIRST_YEAR, PROMO_ROOT / str(FIRST_YEAR) / cfg['file'])]
    for y in range(FIRST_YEAR + 1, datetime.now().year + 2):
        f = PROMO_ROOT / str(y) / ' '.join(cfg['file'].replace(str(FIRST_YEAR), str(y)).split())
        if f.exists():
            out.append((y, f))
    return out


def end_token(dr):
    """End side of a date range, spaces removed: '26/06 - 30/07/26' -> '30/07/26'."""
    return re.sub(r'\s', '', dr or '').split('-')[-1]


def end_year(dr):
    """Year written on the END of a range ('24/12/26-20/01/27' -> 2027, '4Feb27' -> 2027)."""
    m = re.search(r'(?:\d+[/.]\d+[/.]|[A-Za-z])(\d{2,4})$', end_token(dr))
    return _year_of(int(m.group(1))) if m else None


def pin_year(name, dr, year):
    """Give a period of a `year` file an explicit year, so the frontend never falls back to
    today's year (which shifts every column when the calendar flips). Returns the range."""
    dr = (dr or '').strip()
    # Tops typo '03/02-16-02/27' -> '03/02-16/02/27'
    dr = re.sub(r'^(\d+/\d+)-(\d+)-(\d+/\d+)$', r'\1-\2/\3', dr)
    # The Mall '7 Jan - 4 Feb' (no year): append the END year (Dec -> Jan ends next year)
    mm = re.match(r'^(\d+\s*([A-Za-z]{3})[A-Za-z]*\s*-\s*\d+[\s-]*([A-Za-z]{3})[A-Za-z]*)\s*(\d{2,4})?$', dr)
    if mm and mm.group(2).lower() in MONTH_NAMES and mm.group(3).lower() in MONTH_NAMES:
        wrap = MONTH_NAMES.index(mm.group(3).lower()) < MONTH_NAMES.index(mm.group(2).lower())
        if not mm.group(4):
            return f'{dr} {(year + wrap) % 100:02d}'
        # A year-Y plan's Nov/Dec -> Jan slot ends in Y+1; '25 Nov - 5 Jan27' in the 2027 file
        # is a copied-over year typo that would drop the column into the previous year.
        if wrap and _year_of(int(mm.group(4))) == year:
            print(f'    (!)  "{name}" {dr!r}: end year looks one short, read as {year + 1}')
            return f'{mm.group(1)} {(year + 1) % 100:02d}'
    # Bare month name (Homepro 'Jan') with no date, or a garbage year (Foodland '1-31/10/202')
    n = name.strip().lower()
    if n in MONTH_NAMES and end_year(dr) not in (year - 1, year, year + 1):
        mo = MONTH_NAMES.index(n) + 1
        return f'1/{mo:02d}-{calendar.monthrange(year, mo)[1]}/{mo:02d}/{year % 100:02d}'
    return dr
OUT = Path('src/promo_data.js')


def write_if_changed(path, text):
    """Write unless only the GENERATED_AT / '// Generated:' timestamp would change, so a
    no-op run leaves git clean and the daily job commits/deploys nothing."""
    strip = lambda s: re.sub(r'.*(GENERATED_AT|// Generated:).*', '', s)
    if path.exists() and strip(path.read_text(encoding='utf-8')) == strip(text):
        return False
    path.write_text(text, encoding='utf-8')
    return True

# Fill colours (openpyxl ARGB AARRGGBB) grouped into families. The *meaning* of a
# family differs per retailer (Tops yellow=media but Villa yellow=field — the stores
# literally swap them), so we map hex -> family here and family -> activity per store.
COLOR_FAMILY = {
    'FFFFFF00': 'yellow', 'FFFFC000': 'yellow', 'FFFFFF99': 'yellow',
    'FFC65911': 'orange', 'FFFF9933': 'orange', 'FFED7D31': 'orange',
    'FF99FF99': 'green', 'FF92D050': 'green', 'FF00B050': 'green',
    'FFCE60D1': 'purple', 'FFE3A5E5': 'purple',
}
# Clearance is ONLY the bright cyan-blue FF00B0F0 (it paints a whole row for a clearance
# item). The lighter blues (FFA3DBFF/FF76E3FF/FF33CCCC) are just price highlights, NOT
# clearance — grouping them caused false CLEAR badges (e.g. L'Arbre Vert).
CLEARANCE_COLORS = {'FF00B0F0'}
DISCON_COLORS = {'FFFF0000'}
# Ignore: pink/grey header highlighting + the light-blue price highlights
IGNORE_COLORS = {'FFFF99FF', 'FFFF9999', 'FFD9D9D9', 'FFBDD7EE', 'FFE2EFDA',
                 'FFA3DBFF', 'FF76E3FF', 'FF33CCCC', 'FFBDD7EE'}

# Global default: orange = ลงพื้นที่ (field), yellow = ลงสื่อ (media).
ACTIVITY_BY_FAMILY = {'yellow': 'media', 'orange': 'field', 'purple': 'media', 'green': 'field'}

# Per-retailer overrides for stores that use colours differently.
# Only supply keys that differ from the global default above.
RETAILER_ACTIVITY_OVERRIDE = {
    'TWD': {'orange': 'media'},   # TWD: FFC65911 = ลงสื่อ, not field. No field activity in TWD.
    'Villa': {'yellow': 'field'}, # Villa: yellow FFFFFF00 = ลงพื้นที่ (field), e.g. Vnew — the store
                                  # swaps yellow/media the way Tops uses it (Tops yellow = media).
}

# Branch-exclusive promos: a fill colour that means "this promo runs at selected branches
# only" rather than any media/field activity. Villa paints these green (FF92D050) and notes
# "เฉพาะสาขาเควิลเลจ" (K.Village only). Surfaced as a per-cell flag, NOT an activity, so it
# doesn't get mis-drawn as a field/media dot.
BRANCH_EXCLUSIVE_COLORS = {
    'Villa': {'FF92D050'},
}

LOOKS_KEYWORDS = ['looks', 'magazine']
SKIP_HEADER_KEYWORDS = {'total', 'remark', 'note', 'หมายเหตุ', 'grand total', 'sub total'}

# Brands sold WITHOUT 7% VAT (pet food). Their RSP is already net, so dividing by
# 1.07 understates ex-VAT price and overstates the compensate. Matched by barcode via
# the master data.js brand (promo rows have blank brand), prefix so all VITAKRAFT
# sub-brands (CAT/DOG/Bird/Rabbit/Rodent) qualify.
NON_VAT_BRAND_PREFIXES = ('VITAKRAFT',)


def load_non_vat_barcodes():
    """Read src/data.js (generated first by convert_to_data.py) and return the set of
    barcodes whose master brand is a non-VAT brand. The array is valid JSON."""
    try:
        txt = Path('src/data.js').read_text(encoding='utf-8')
        start = txt.index('[', txt.index('PRODUCT_DATA'))
        end = txt.rindex(']') + 1
        items = json.loads(txt[start:end])
    except Exception as e:
        print(f'  (!)  Could not load data.js for non-VAT brands: {e}')
        return set()
    s = {str(it.get('barcode', '')) for it in items
         if str(it.get('brand', '')).upper().startswith(NON_VAT_BRAND_PREFIXES)}
    return s


def _year_of(y):
    """2-digit -> 2000s, Buddhist 4-digit (>2400) -> Gregorian, else pass through."""
    if y > 2400:
        return y - 543
    if y < 100:
        return 2000 + y
    return y


# Short month name -> 0-indexed month, for Homepro's bare "Jan".."Dec" period names.
MONTH_NAMES = ['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec']


def parse_start_date(date_range, year_hint=None):
    """First date of a range like '7/01-20/01/26' -> ISO '2026-01-07'.
    Also handles Villa's dot format ('25.06.26 - 22.07.26'), the day-range/slash format
    used by Big C and Foodland's Thai-Buddhist name field ('5-25/1/23', '1-31/1/2569'),
    and Villa's bare 'MonthlyN' / Homepro's bare 'Jan'..'Dec' names (needs year_hint since
    those carry no year of their own). Returns None for un-parseable cells ('SP6', '')."""
    if not date_range:
        return None
    s = str(date_range).strip()
    # Villa: "25.06.26 - 22.07.26" (dots)
    dot = re.match(r'(\d{1,2})\.(\d{1,2})\.(\d{2,4})', s)
    if dot:
        day, month, y = int(dot.group(1)), int(dot.group(2)), int(dot.group(3))
        if 1 <= month <= 12 and 1 <= day <= 31:
            return f'{_year_of(y):04d}-{month:02d}-{day:02d}'
        return None
    # Big C "5-25/1/23" / Foodland name "1-31/1/2569": leading day, dash, day2/month/year
    dash = re.match(r'(\d{1,2})\s*-\s*\d{1,2}\s*/\s*(\d{1,2})\s*/\s*(\d{2,4})\s*$', s)
    if dash:
        day, month, y = int(dash.group(1)), int(dash.group(2)), int(dash.group(3))
        if 1 <= month <= 12 and 1 <= day <= 31:
            return f'{_year_of(y):04d}-{month:02d}-{day:02d}'
        return None
    # Standard slash format: "D/M-D/M/YY" or "D/M/YY". When the start carries its own year
    # ("10/12/2026-6/1/2027", Lotus) use it — the trailing year belongs to the end date.
    m = re.match(r'(\d{1,2})\s*/\s*(\d{1,2})', s)
    yr = re.match(r'\d{1,2}\s*/\s*\d{1,2}\s*/\s*(\d{2,4})', s) or re.search(r'/(\d{2,4})\s*$', s)
    if m and yr:
        day, month = int(m.group(1)), int(m.group(2))
        y = _year_of(int(yr.group(1)))
        # '23/12-5/01/27' crosses New Year: the one written year is the END's, so start is a year earlier.
        end = re.search(r'-\s*\d{1,2}\s*/\s*(\d{1,2})\s*/\s*\d{2,4}\s*$', s)
        if end and not re.match(r'\d{1,2}\s*/\s*\d{1,2}\s*/', s) and month > int(end.group(1)):
            y -= 1
        if 1 <= month <= 12 and 1 <= day <= 31:
            return f'{y:04d}-{month:02d}-{day:02d}'
        return None
    if year_hint is None:
        return None
    # Villa bare "Monthly7" -> 1st of that month
    mn = re.match(r'^Monthly(\d{1,2})$', s, re.IGNORECASE)
    if mn:
        month = int(mn.group(1))
        if 1 <= month <= 12:
            return f'{year_hint:04d}-{month:02d}-01'
        return None
    # Homepro bare "Jan".."Dec" -> 1st of that month
    if s[:3].lower() in MONTH_NAMES:
        month = MONTH_NAMES.index(s[:3].lower()) + 1
        return f'{year_hint:04d}-{month:02d}-01'
    return None


def _selftest_parse_start_date():
    """Run with: python -c "import convert_promo; convert_promo._selftest_parse_start_date()" """
    cases = [
        ('7/01-20/01/26', None, '2026-01-07'),           # Tops/standard slash
        ('25.06.26 - 22.07.26', None, '2026-06-25'),      # Villa dot format
        ('5-25/1/23', None, '2023-01-05'),                # Big C day-range/slash
        ('1-31/1/2569', None, '2026-01-01'),              # Foodland Thai-Buddhist name
        ('23/7-5/8/2569', None, '2026-07-23'),            # Foodland cross-month, Buddhist year
        ('10/12/2026-6/1/2027', None, '2026-12-10'),      # Lotus: start carries its own year
        ('22/10/26 - 18/11/26', None, '2026-10-22'),      # Watsons: both sides carry year
        ('23/12-5/01/27', None, '2026-12-23'),            # Tops: crosses New Year, end year only
        ('23/12-5/1/2570', None, '2026-12-23'),           # same, Buddhist year
        ('Monthly7', 2026, '2026-07-01'),                 # Villa bare name fallback
        ('Jan', 2026, '2026-01-01'),                      # Homepro bare name fallback
        ('SP6', None, None),                              # unparseable -> None
        ('', None, None),                                 # empty -> None
    ]
    for date_range, year_hint, expected in cases:
        got = parse_start_date(date_range, year_hint=year_hint)
        assert got == expected, f'parse_start_date({date_range!r}, year_hint={year_hint}) = {got!r}, expected {expected!r}'
    print(f'_selftest_parse_start_date: {len(cases)} cases OK')
    pins = [  # (name, dateRange, file year, expected pinned range)
        ('Jan', '', 2027, '1/01-31/01/27'),                         # Homepro: no date row
        ('Oct', '1-31/10/202', 2027, '1/10-31/10/27'),              # Foodland truncated year
        ('Jan', '1-31/01/26', 2027, '1-31/01/26'),                  # stale copy: left, then dropped
        ('2707/08', '03/02-16-02/27', 2027, '03/02-16/02/27'),      # Tops dash typo
        ('Jan', '7 Jan - 4 Feb', 2027, '7 Jan - 4 Feb 27'),         # The Mall, no year
        ('Dec', '25 Nov - 5 Jan', 2027, '25 Nov - 5 Jan 28'),       # The Mall, crosses new year
        ('Dec', '25 Nov - 5 Jan27', 2027, '25 Nov - 5 Jan 28'),     # The Mall, year one short
        ('Dec', '3 Dec -6 Jan27', 2026, '3 Dec -6 Jan27'),          # already right
    ]
    for name, dr, y, expected in pins:
        got = pin_year(name, dr, y)
        assert got == expected, f'pin_year({name!r}, {dr!r}, {y}) = {got!r}, expected {expected!r}'
    assert end_year('24/12/26-20/01/27') == 2027 and end_year('7/01-20/01') is None
    assert end_token('26/06 - 30/07/26') == end_token('26/06-30/07/26')
    print(f'_selftest_pin_year: {len(pins)} cases OK')


def load_barcode_brands():
    """barcode -> master brand, from src/data.js (same source as load_non_vat_barcodes)."""
    try:
        txt = Path('src/data.js').read_text(encoding='utf-8')
        start = txt.index('[', txt.index('PRODUCT_DATA'))
        end = txt.rindex(']') + 1
        items = json.loads(txt[start:end])
    except Exception as e:
        print(f'  (!)  Could not load data.js for brands: {e}')
        return {}
    return {str(it.get('barcode', '')): str(it.get('brand', '')) for it in items}


def build_notification_schedule(promo_meta, all_products, barcode_brand):
    """One entry per (retailer, period) that has >=1 item with a non-empty activities list
    and a parseable start date."""
    year_hint = FIRST_YEAR
    sched = []
    for retailer, meta in promo_meta.items():
        for p in meta['periods']:
            # dateRange first; fall back to the period name itself (Foodland's date text
            # ends up in the name column, see CONFIG comment) then to month-only inference
            # (Villa 'MonthlyN' / Homepro 'Jan'..'Dec') using the source folder's year.
            start = (parse_start_date(p.get('dateRange', ''))
                     or parse_start_date(p['name'], year_hint=year_hint))
            if not start:
                continue
            acts, brands = set(), set()
            for prod in all_products:
                if prod['retailer'] != retailer:
                    continue
                pd = prod['periods'].get(p['name'])
                if not pd or not pd.get('activities'):
                    continue
                acts.update(pd['activities'])
                b = barcode_brand.get(prod['barcode']) or prod.get('brand') or ''
                if b:
                    brands.add(b)
            if not acts:
                continue
            sched.append({
                'retailer': retailer,
                'period': p['name'],
                'startDate': start,
                'activities': sorted(acts),
                'brands': sorted(brands),
                'title': f"{retailer} {p['name']}",
            })
    return sched


def load_existing_promo_data(path=OUT):
    """Load the generated exports needed for a retailer-scoped refresh."""
    text = path.read_text(encoding='utf-8')

    def extract(pattern, label):
        match = re.search(pattern, text, re.DOTALL)
        if not match:
            raise ValueError(f'Could not find {label} in {path}')
        return json.loads(match.group(1))

    retailers = extract(r'export const PROMO_RETAILERS = (\[.*?\]);', 'PROMO_RETAILERS')
    meta = extract(r'export const PROMO_META = (\{.*?\});\n\nconst promoData', 'PROMO_META')
    products = extract(r'const promoData = (\[.*?\]);\n\nexport default', 'promoData')
    return products, meta, retailers


def merge_retailer_refresh(existing_products, existing_meta, existing_retailers,
                           retailer, refreshed_products, refreshed_periods):
    """Replace one retailer while preserving every other generated value."""
    products = [p for p in existing_products if p.get('retailer') != retailer]
    products.extend(refreshed_products)

    meta = {name: value for name, value in existing_meta.items() if name != retailer}
    meta[retailer] = {
        'periods': [
            {'name': p['name'], 'dateRange': p.get('dateRange', '')}
            for p in refreshed_periods
        ]
    }

    retailers = [name for name in existing_retailers if name != retailer]
    retailers.append(retailer)
    return products, meta, retailers


# Per-retailer config: file name, sheets, and which row the header is on (1-indexed)
# Adjust header_row and column indices if the script misreads a file.
CONFIG = {
    'Tops': {
        'file': 'Tops - Activity Promotion 2026.xlsx',
        'sheets': ['VCAN', 'อาหารสัตว์'],
        'header_row': 9,
        'cols': {'barcode': 1, 'product': 2, 'pack': 3, 'cost': 4, 'rsp': 5, 'gp': 6, 'period_start': 7},
    },
    'Villa': {
        'file': 'Villa - Activity Promotion 2026.xlsx',
        'sheets': ['Plan Update', 'Moola'],
        'header_row': 8,
        # Both Villa sheets put period NAMES (Monthly1..N) on the row directly above the
        # Barcode row (Plan Update: names r7/barcode r8; Moola: names r6/barcode r7). Their
        # date rows are stale 2022/2023 template values, so we show the Monthly label only.
        'period_names_above': True,
        # A=Barcode, B=Item code, C=Product, D=Pack, E=Cost, F=RSP, G=GP%, H+=periods
        'cols': {'barcode': 1, 'product': 3, 'pack': 4, 'cost': 5, 'rsp': 6, 'gp': 7, 'period_start': 8},
    },
    'Big C': {
        'file': 'Big C - Activity Promotion 2026.xlsx',
        'sheets': None,  # first sheet only
        'header_row': 7,
        # Columns are spread out: A=Barcode, B=Product, C=Pack, D=Cost, G=RSP, H=ปรับราคา,
        # J=GP%, then periods Bro1.. start at L. (RSP/GP are NOT at E/F like other files.)
        'cols': {'barcode': 1, 'product': 2, 'pack': 3, 'cost': 4, 'rsp': 7, 'gp': 10, 'period_start': 12},
    },
    'Boots': {
        'file': 'Boots Plan promotion  2026.xlsx',
        'sheets': ['Sheet1'],
        'header_row': 3,
        # Col A empty, B=Barcode, C=Item code, D=Product, E=Pack, F=Cost, G=RSP, H=GP%, I+=periods
        'cols': {'barcode': 2, 'product': 4, 'pack': 5, 'cost': 6, 'rsp': 7, 'gp': 8, 'period_start': 9},
    },
    'Foodland': {
        'file': 'Foodland - Activity Promotion 2026.xlsx',
        'sheets': None,
        'header_row': 7,
        # A=No (hidden, inserted Oct 2026), B=Barcode, C=Code Foodland, D=Product, E=Pack,
        # F=Cost, G=RSP, H=GP%, I+=periods
        'cols': {'barcode': 2, 'product': 4, 'pack': 5, 'cost': 6, 'rsp': 7, 'gp': 8, 'period_start': 9},
    },
    'Homepro': {
        'file': 'Homepro - Activity Promotion 2026.xlsx',
        'sheets': None,
        'header_row': 6,
        # A=Barcode, B=Article, C=Product, D=Pack, E=Cost, F=RSP, G=GP%, H+=periods
        'cols': {'barcode': 1, 'product': 3, 'pack': 4, 'cost': 5, 'rsp': 6, 'gp': 7, 'period_start': 8},
    },
    'Lotus': {
        'file': 'Lotus - Activity Promotion 2026.xlsx',
        'sheets': None,
        'header_row': 7,
        # Columns differ per year (2027 added one before Product and titles barcode "UPC"), so
        # find them by header title. Periods start right after GP%. A missing title rejects the sheet.
        'titles': {'barcode': ('barcode', 'upc'), 'product': ('product',), 'pack': ('pack size',),
                   'cost': ('cost',), 'rsp': ('rsp',), 'gp': ('gp%',)},
    },
    'TWD': {
        'file': 'TWD - Activity Promotion 2026.xlsx',
        'sheets': ['TWD'],
        'header_row': 5,
        # Columns alternate month + brochure: Jan, Bro.1, Feb, Bro.2 ... A value in a 'Bro.N'
        # column = a media (brochure) placement, so treat those as media regardless of colour.
        'bro_is_media': True,
        # A=Barcode, B=Item Code, C=Product, D=Pack, E=Cost, F=RSP, G=GP%, H+=periods
        'cols': {'barcode': 1, 'product': 3, 'pack': 4, 'cost': 5, 'rsp': 6, 'gp': 7, 'period_start': 8},
    },
    'Watsons': {
        'file': 'Watsons - Activity Promotion 2026.xlsx',
        'sheets': ['VCAN(SUNDAE)'],
        'header_row': 8,
        'cols': {'barcode': 1, 'product': 2, 'pack': 3, 'cost': 4, 'rsp': 5, 'gp': 6, 'period_start': 7},
    },
    'Golden Place': {
        'file': 'Gloden Place - Activity Promotion 2026.xlsx',  # file really is spelled "Gloden"
        'sheets': None,
        'header_row': 3,
        # A=No, B=Barcode, C=Code, D=Product, E=Pack, F=Cost, G=RSP, H=GP%, I+=periods
        'cols': {'barcode': 2, 'product': 4, 'pack': 5, 'cost': 6, 'rsp': 7, 'gp': 8, 'period_start': 9},
    },
    'The Mall': {
        'file': 'The Mall - Activity Promotion 2026.xlsx',
        'sheets': None,
        'header_row': 4,
        'mprice_names': True,  # tidy "MPrice (Jan)" duplicates into "M Price Jan 1/2"
        # A=Barcode, B=Item Code, C=Product, D=Pack, E=Cost, F=RSP, G=GP%, H+=periods.
        # Each month = monthly column + two 2-week "M Price" columns; dates on the row below.
        'cols': {'barcode': 1, 'product': 3, 'pack': 4, 'cost': 5, 'rsp': 6, 'gp': 7, 'period_start': 8},
    },
    # Central: add path when available
    # 'Central Department': {
    #     'file': 'Central - Activity Promotion 2026.xlsx',
    #     'sheets': None,
    #     'header_row': 8,
    #     'cols': {'barcode': 1, 'product': 2, 'pack': 3, 'cost': 4, 'rsp': 5, 'gp': 6, 'period_start': 7},
    # },
}


def is_barcode(val):
    s = str(val or '').strip().split('.')[0]  # handle float barcodes
    return s.isdigit() and len(s) >= 8


def fmt_date_cell(val):
    """Render a date-range cell as a compact single-line string. Excel often stores these
    as datetime objects which str() turns into '2022-11-08 00:00:00' (long, wraps) — collapse
    those to 'DD/MM/YY'. Plain strings are just whitespace-collapsed."""
    from datetime import datetime, date
    if isinstance(val, (datetime, date)):
        return val.strftime('%d/%m/%y')
    return ' '.join(str(val).split())  # collapse internal whitespace/newlines


def get_fill_color(cell):
    """Return ARGB hex string if cell has a solid fill, else None."""
    try:
        fill = cell.fill
        if fill and fill.fill_type == 'solid':
            c = fill.fgColor
            if c.type == 'rgb':
                rgb = c.rgb.upper()
                if rgb not in ('00000000', 'FFFFFFFF', 'FF000000'):
                    return rgb
    except Exception:
        pass
    return None


def detect_marks(cell, retailer):
    """Inspect one promo cell and return (activities, is_blue, has_comment, is_branch, is_discon).
      - activities: list of 'media'/'field'/'looks' (LOOKS from a comment, others via the
        global colour map).
      - is_blue: True if FF00B0F0-filled (whole-row clearance flag, accumulated per product).
      - has_comment: True if the cell carries any comment (so we don't drop a LOOKS note that
        sits on an empty price cell).
      - is_branch: True if the fill marks a branch-exclusive promo (e.g. Villa green = K.Village).
      - is_discon: True if the cell is painted the discontinue red (FFFF0000).
    """
    acts = []
    is_blue = False
    has_comment = False
    is_branch = False
    is_discon = False
    try:
        if cell.comment:
            has_comment = True
            if 'look' in cell.comment.text.lower():
                acts.append('looks')
    except Exception:
        pass
    color = get_fill_color(cell)
    if color and color not in IGNORE_COLORS:
        if color in DISCON_COLORS:
            is_discon = True  # surfaced per-period so the app can span "ยกเลิกขาย" to year-end
        elif color in BRANCH_EXCLUSIVE_COLORS.get(retailer, set()):
            is_branch = True  # branch-only promo, not a media/field activity
        elif color in CLEARANCE_COLORS:
            is_blue = True
        else:
            fam = COLOR_FAMILY.get(color)
            if fam:
                override = RETAILER_ACTIVITY_OVERRIDE.get(retailer, {})
                act = override.get(fam, ACTIVITY_BY_FAMILY.get(fam))
                if act and act not in acts:
                    acts.append(act)
    return acts, is_blue, has_comment, is_branch, is_discon


def num(val):
    """Safely convert to float or None."""
    try:
        return float(val) if val is not None else None
    except (ValueError, TypeError):
        return None


def cell_title(val):
    """Header text for comparing: lower case, whitespace collapsed."""
    return ' '.join(str(val or '').split()).lower()


def cols_from_titles(header_row, titles):
    """1-based column numbers (same shape as CONFIG 'cols') read from a header row, plus the
    keys whose title was not found."""
    found = [cell_title(cell.value) for cell in header_row]
    cols = {key: next((i for i, t in enumerate(found, 1) if t in names), None)
            for key, names in titles.items()}
    missing = [key for key, col in cols.items() if col is None]
    if not missing:
        cols['period_start'] = cols['gp'] + 1
    return cols, missing


def detect_header_row(rows, cfg_fallback, barcode_titles=('barcode',)):
    """Find the row index (0-based) containing 'Barcode' in the first few columns.
    Sheets in the same file can have headers on different rows (e.g. Tops VCAN row 9
    vs อาหารสัตว์ row 3), so we detect per-sheet instead of trusting one config value."""
    for ri, row in enumerate(rows[:20]):
        for ci in range(0, 4):
            if ci < len(row):
                v = row[ci].value
                if cell_title(v) in barcode_titles:
                    return ri
    return cfg_fallback - 1  # fall back to config (1-indexed -> 0-indexed)


def looks_like_period(name, date_range):
    """Real periods are dates or month/cycle labels ('2603/04', 'Jan', 'SP6'). Junk
    columns from mis-structured sheets hold promo *values* ('75', 'buy 2 get 1',
    'Buy2 145') — reject pure numbers and promo-keyword strings."""
    n = str(name).strip().lower()
    if not n:
        return False
    # pure number (with optional decimal/comma) = a promo price, not a period
    if n.replace('.', '').replace(',', '').isdigit():
        return False
    # promo-deal wording leaked into a header
    if any(k in n for k in ('buy', 'get', 'free', 'แถม', 'ซื้อ')):
        return False
    return True


def parse_sheet(ws, cfg, retailer, non_vat=frozenset()):
    """Parse one worksheet, return (products list, periods list)."""
    rows = list(ws.iter_rows(values_only=False))
    titles = cfg.get('titles')
    barcode_titles = titles['barcode'] if titles else ('barcode',)
    h = detect_header_row(rows, cfg['header_row'], barcode_titles)
    if h >= len(rows):
        print(f'    (!)  Header row out of range (sheet has {len(rows)} rows)')
        return [], []

    if titles:
        c, missing = cols_from_titles(rows[h], titles)
        if missing:
            print(f'    FAIL "{ws.title}": no column titled {", ".join(missing)} in row {h + 1} — '
                  f'title changed? Update CONFIG["{retailer}"]["titles"]')
            return [], []
    else:
        c = cfg['cols']
    ps = c['period_start'] - 1  # 0-indexed

    # Planners insert/delete columns (Foodland gained a "No" column at A), which silently
    # shifts every fixed index. Refuse to guess: the configured barcode column must hold
    # the "Barcode" header, otherwise the caller keeps this retailer's last good data.
    hdr = rows[h][c['barcode'] - 1].value if c['barcode'] - 1 < len(rows[h]) else None
    if cell_title(hdr) not in barcode_titles:
        print(f'    FAIL "{ws.title}": column {c["barcode"]} header is {hdr!r}, not "Barcode" — '
              f'columns shifted? Update CONFIG["{retailer}"]["cols"]')
        return [], []

    # Period-name row location varies. Villa's two sheets both put the period NAMES
    # (Monthly1..N) on the row directly above the Barcode row — and detect_header_row
    # finds that Barcode row per sheet — so 'period_names_above' = h - 1 works for both,
    # unlike a fixed row number which only matched one sheet.
    if cfg.get('period_names_above'):
        name_row_i = h - 1
        # Date range sits 2 rows above the period-name row on Villa's "Plan Update" (VCAN)
        # sheet → real 2026 ranges. The "Moola" sheet is offset differently, so this lands on
        # an empty row there, dodging its stale 2022/23 template dates. Plan Update is parsed
        # first and the period union keeps first-seen, so Villa gets the good dates.
        # ponytail: row-offset coincidence; if Villa's sheet layout shifts, re-check this.
        date_row_i = name_row_i - 2
    else:
        name_row_i = (cfg['period_name_row'] - 1) if cfg.get('period_name_row') else h
        date_row_i = (cfg['period_date_row'] - 1) if cfg.get('period_date_row') else h + 1
    name_row = rows[name_row_i] if 0 <= name_row_i < len(rows) else []
    date_row = rows[date_row_i] if (date_row_i is not None and date_row_i < len(rows)) else []

    # Extract period column definitions
    periods = []
    seen_names = set()
    for ci in range(ps, len(name_row)):
        cell = name_row[ci]
        date_range = ''
        if ci < len(date_row) and date_row[ci].value:
            date_range = fmt_date_cell(date_row[ci].value)
        name = str(cell.value or '').strip()
        # Sub-period columns (Foodland's 14-day "23/7-5/8/2569" next to the monthly "Aug")
        # carry a date but no name — name them by their date. Only a parseable date counts,
        # so trailing calc columns ("RSP ถอดvat", "compensate") stay excluded.
        if not name and parse_start_date(date_range):
            name = date_range
        if not name or name.lower() in SKIP_HEADER_KEYWORDS:
            continue
        if not looks_like_period(name, date_range):
            continue  # skip junk columns (promo values, calc columns)
        # The Mall: "MPrice (Jan)", "Mprice  (Oct)" repeated per 2-week slot -> "M Price Jan 1", "Jan 2", ...
        mp = cfg.get('mprice_names') and re.match(r'm\s*price\s*\(\s*(\w+)\s*\)', name, re.I)
        if mp:
            mon = mp.group(1)[:3].title()
            n = 1
            while f'M Price {mon} {n}' in seen_names:
                n += 1
            name = f'M Price {mon} {n}'
        if name in seen_names:
            name = f'{name}_{ci}'  # deduplicate
        seen_names.add(name)
        periods.append({'name': name, 'dateRange': date_range, 'colIdx': ci})

    # Pre-scan: find which (period_col_idx, data_row_offset) pairs carry a LOOKS comment.
    # Planners often note "LOOKs Magazine" only on the first row of a product group; the
    # other variants in the same group just have the media fill colour. We propagate LOOKS
    # to any row within LOOKS_PROXIMITY of a LOOKS-commented cell in the same period column.
    LOOKS_PROXIMITY = 25  # rows
    looks_by_col = {}  # col_idx -> [row_offsets with LOOKS comment]
    for ri_off, row in enumerate(rows[h + 2:]):
        for p in periods:
            ci = p['colIdx']
            if ci < len(row):
                try:
                    c2 = row[ci]
                    if c2.comment and 'look' in c2.comment.text.lower():
                        looks_by_col.setdefault(ci, []).append(ri_off)
                except Exception:
                    pass

    def near_looks(ri_off, col_idx):
        for r in looks_by_col.get(col_idx, []):
            if abs(r - ri_off) <= LOOKS_PROXIMITY:
                return True
        return False

    # Parse product rows (skip header + date rows). Track the real 1-based row number so we
    # can skip rows the planner hid in Excel (hidden = intentionally excluded from the plan).
    products = []
    for ri_off, row in enumerate(rows[h + 2:]):
        row_num = h + 2 + ri_off + 1  # 1-based Excel row
        if ws.row_dimensions[row_num].hidden:
            continue
        if len(row) <= c['barcode'] - 1:
            continue
        bc_cell = row[c['barcode'] - 1]
        bc_val = bc_cell.value if bc_cell else None
        if not is_barcode(bc_val):
            continue

        # Normalize barcode
        barcode = str(int(float(str(bc_val).strip()))) if bc_val else ''
        if len(barcode) == 11:
            barcode = '0' + barcode
        if len(barcode) < 8:
            continue

        prod_cell = row[c['product'] - 1] if c['product'] - 1 < len(row) else None
        product = str(prod_cell.value or '').strip() if prod_cell else ''
        # Remove non-breaking spaces (\xa0), soft-hyphens (\xad), and other invisible
        # Unicode control/format characters that appear in some Excel cells (e.g. Combat·name)
        product = product.replace('\xa0', ' ').replace('\xad', '').replace('​', '').strip()
        product = ' '.join(product.split())  # collapse internal whitespace
        if not product or product.lower() in ('total', 'grand total'):
            continue

        pack_cell = row[c['pack'] - 1] if c['pack'] - 1 < len(row) else None
        pack = str(pack_cell.value or '').strip() if pack_cell else ''

        cost_cell = row[c['cost'] - 1] if c['cost'] - 1 < len(row) else None
        cost = num(cost_cell.value if cost_cell else None)

        # Non-VAT (pet food) RSP is already net — don't strip a 7% that isn't there.
        vat_div = 1.0 if barcode in non_vat else 1.07

        rsp_cell = row[c['rsp'] - 1] if c['rsp'] - 1 < len(row) else None
        rsp_inc = num(rsp_cell.value if rsp_cell else None)
        rsp_ex = round(rsp_inc / vat_div, 4) if rsp_inc else None

        gp_cell = row[c['gp'] - 1] if c['gp'] - 1 < len(row) else None
        gp_raw = num(gp_cell.value if gp_cell else None)
        # GP stored as decimal (0.35) or percent (35) — normalize to decimal
        gp = gp_raw if gp_raw is not None and gp_raw <= 1.0 else (gp_raw / 100 if gp_raw else None)

        # Parse period cells
        period_data = {}
        any_blue = False  # blue paints the whole row -> product is a clearance item
        discon_from = None  # first period painted the discontinue red -> spans to year-end
        bro_is_media = cfg.get('bro_is_media')
        for p in periods:
            ci = p['colIdx']
            if ci >= len(row):
                continue
            cell = row[ci]
            val = cell.value
            blank = val is None or (isinstance(val, str) and not val.strip())

            activities, is_blue, has_comment, is_branch, is_discon = detect_marks(cell, retailer)
            if is_blue:
                any_blue = True
            if is_discon and discon_from is None:
                discon_from = p['name']  # earliest red cell = discontinued from this period on
            # TWD encodes media as the brochure ('Bro.N') columns themselves — a value in one
            # means the SKU is placed in that brochure, regardless of fill colour.
            is_bro = bro_is_media and 'bro' in str(p['name']).lower()
            if is_bro and not blank and 'media' not in activities:
                activities.append('media')

            # LOOKS propagation: planners note "LOOKs Magazine" on ONE cell per group then
            # use plain media fill on the other rows.  If this cell has 'media' and a LOOKS
            # comment exists in the same period column within LOOKS_PROXIMITY rows, upgrade
            # the media activity to 'looks'.  Brochure-based media (Bro.N columns) is
            # excluded — it's a different kind of media placement.
            if 'media' in activities and 'looks' not in activities and not is_bro:
                if near_looks(ri_off, p['colIdx']):
                    activities = ['looks' if a == 'media' else a for a in activities]

            # Keep the cell only if it carries something to show: a price, an activity
            # (incl. a LOOKS note that sits on an empty cell), a branch-exclusive mark, or a
            # brochure placement.
            if blank and not activities and not is_branch and not (is_bro and has_comment):
                continue

            sale_price = None
            sale_label = None
            if not blank:
                if isinstance(val, (int, float)):
                    sale_price = float(val)
                else:
                    v = num(str(val).replace(',', ''))
                    sale_price = v if v is not None else None
                    if v is None:
                        sale_label = str(val).strip()  # e.g. "Buy2Get1", "3for499"

            # Compensate = RSP_ex - (sale_price_inc / vat_div)
            compensate = None
            if sale_price is not None and rsp_ex is not None:
                compensate = round(rsp_ex - (sale_price / vat_div), 4)

            cell_out = {
                'salePrice': sale_price,
                'saleLabel': sale_label,
                'activities': activities,
                'compensate': compensate,
            }
            if is_branch:
                cell_out['branchExclusive'] = True  # K.Village-only promo (Villa green)
            period_data[p['name']] = cell_out

        if period_data or discon_from:  # include rows with a promo period OR a discontinue mark
            prod_out = {
                'retailer': retailer,
                'barcode': barcode,
                'product': product,
                'brand': '',   # filled in by App.jsx via rawData barcode lookup
                'company': '',
                'packSize': pack,
                'rspExVat': rsp_ex,
                'rspIncVat': rsp_inc,
                'cost': cost,
                'gp': gp,
                'clearance': any_blue,  # product-level clearance flag
                'periods': period_data,
            }
            if discon_from:
                prod_out['disconFrom'] = discon_from  # "ยกเลิกขาย" from this period through year-end
            products.append(prod_out)

    return products, periods


def main(retailer_filter=None):
    all_products = []
    promo_meta = {}
    promo_retailers = []

    non_vat_barcodes = load_non_vat_barcodes()
    print(f'  Non-VAT barcodes loaded: {len(non_vat_barcodes)}')
    assert non_vat_barcodes, 'No non-VAT barcodes found — data.js missing/changed? (Vitakraft lookup failed)'

    configs = ((retailer_filter, CONFIG[retailer_filter]),) if retailer_filter else CONFIG.items()
    refreshed_products = []
    refreshed_periods = []

    # A broken/missing sheet must not silently wipe a retailer off the dashboard: on a full
    # run, fall back to that retailer's last generated data and say so loudly.
    previous = load_existing_promo_data() if (not retailer_filter and OUT.exists()) else ([], {}, [])
    kept_stale = []

    def keep_previous(retailer):
        old = [p for p in previous[0] if p.get('retailer') == retailer]
        if not old or retailer not in previous[1]:
            print(f'    (!)  {retailer}: no previous data to keep — retailer omitted')
            return
        all_products.extend(old)
        promo_meta[retailer] = previous[1][retailer]
        promo_retailers.append(retailer)
        kept_stale.append(retailer)
        print(f'    (!)  {retailer}: KEPT PREVIOUS DATA ({len(old)} products) — fix the sheet/CONFIG')

    later_failed = []  # later-year files that did not parse (base year still shown)

    for retailer, cfg in configs:
        retailer_periods = []
        retailer_products = []
        by_barcode = {}    # dedup within a retailer: same barcode -> merge period dicts
        period_year = {}   # period name -> year of the file it first came from
        base_ok = True

        for year, fpath in year_files(cfg):
            base = year == FIRST_YEAR
            if not fpath.exists():
                print(f'  (!)  Skipping {retailer}: not found at {fpath}')
                base_ok = False
                break
            print(f'  Parsing {retailer} {year}...')
            try:
                wb = openpyxl.load_workbook(fpath, read_only=False, data_only=True)
            except Exception as e:
                print(f'    FAIL Failed to open: {e}')
                if base:
                    base_ok = False
                    break
                later_failed.append(f'{retailer} {year}')
                continue

            got = 0
            for sheet_name in cfg.get('sheets') or [wb.sheetnames[0]]:
                if sheet_name not in wb.sheetnames:
                    # Try first sheet as fallback
                    print(f'    (!)  Sheet "{sheet_name}" not found — trying first sheet')
                    sheet_name = wb.sheetnames[0]
                products, periods = parse_sheet(wb[sheet_name], cfg, retailer, non_vat_barcodes)
                got += len(products)

                # Periods: pin the year, drop columns a later-year file still carries from the
                # year before (planners copy last year's sheet; Tops 2027 pet sheet, TWD Apr-Dec
                # are all /26 dates), and suffix a name that a different year already used for
                # a different range ('Jan' -> 'Jan 2027'). Same name + same end date = same period.
                rename = {}  # source name -> new name, or None = dropped stale column
                for pr in periods:
                    name, dr = pr['name'], pin_year(pr['name'], pr['dateRange'], year)
                    ey = end_year(dr)
                    if not base and ey is not None and ey < year:
                        rename[name] = None
                        continue
                    old = next((q for q in retailer_periods if q['name'] == name), None)
                    if old and period_year[name] != year and end_token(old['dateRange']) != end_token(dr):
                        rename[name] = name = f'{name} {year}'
                        old = next((q for q in retailer_periods if q['name'] == name), None)
                    if not old:  # union, first seen wins, source order kept
                        retailer_periods.append({'name': name, 'dateRange': dr})
                        period_year[name] = year

                for prod in products:
                    prod['periods'] = {rename.get(k, k): v for k, v in prod['periods'].items()
                                       if rename.get(k, k) is not None}
                    if prod.get('disconFrom') in rename:
                        prod['disconFrom'] = rename[prod['disconFrom']]
                    bc = prod['barcode']
                    if bc in by_barcode:
                        # merge: keep existing fields, fold in any periods it doesn't have yet
                        for pname, pdata in prod['periods'].items():
                            by_barcode[bc]['periods'].setdefault(pname, pdata)
                        if prod.get('disconFrom') and not by_barcode[bc].get('disconFrom'):
                            by_barcode[bc]['disconFrom'] = prod['disconFrom']
                    else:
                        by_barcode[bc] = prod
                        retailer_products.append(prod)

            wb.close()
            if not got and not base:
                print(f'    FAIL {retailer} {year}: no products parsed — {year} plan NOT shown')
                later_failed.append(f'{retailer} {year}')

        if not base_ok:
            keep_previous(retailer)
            continue

        if retailer_products:
            all_products.extend(retailer_products)
            promo_meta[retailer] = {'periods': retailer_periods}
            promo_retailers.append(retailer)
            if retailer_filter:
                refreshed_products = retailer_products
                refreshed_periods = retailer_periods
            print(f'    OK {len(retailer_products)} products, {len(retailer_periods)} periods')
        else:
            print(f'    (!)  No promo products found (check header_row in CONFIG)')
            if not retailer_filter:
                keep_previous(retailer)

    if retailer_filter:
        if not OUT.exists():
            raise FileNotFoundError(f'Cannot selectively refresh {retailer_filter}: {OUT} is missing')
        if retailer_filter == 'Watsons' and (len(refreshed_products) != 7 or len(refreshed_periods) != 25):
            raise RuntimeError(
                f'Watsons source shape changed: expected 7 products and 25 periods, '
                f'got {len(refreshed_products)} products and {len(refreshed_periods)} periods'
            )
        existing_products, existing_meta, existing_retailers = load_existing_promo_data()
        all_products, promo_meta, promo_retailers = merge_retailer_refresh(
            existing_products, existing_meta, existing_retailers,
            retailer_filter, refreshed_products, refreshed_periods,
        )

    # Write promo_data.js
    now = datetime.now().isoformat()
    js_lines = [
        '// Auto-generated by convert_promo.py — do not edit by hand.',
        f'// Generated: {now}',
        '',
        f'export const GENERATED_AT = {json.dumps(now)};',
        '',
        'export const PROMO_ACTIVITY = {',
        "  field: { label: 'ลงพื้นที่', color: '#06B6D4' },",
        "  media: { label: 'ลงสื่อ', color: '#A855F7' },",
        "  looks: { label: 'LOOKS Magazine', color: '#E879F9' },",
        '};',
        '',
        f'export const PROMO_RETAILERS = {json.dumps(promo_retailers)};',
        '',
        'export const PROMO_META = ' + json.dumps(promo_meta, ensure_ascii=False, indent=2) + ';',
        '',
        'const promoData = ' + json.dumps(all_products, ensure_ascii=False, indent=2) + ';',
        '',
        'export default promoData;',
    ]

    if not write_if_changed(OUT, '\n'.join(js_lines)):
        print('   promo_data.js unchanged (kept previous timestamp)')
    print(f'\nDone -- {len(all_products)} records across {len(promo_retailers)} retailers -> {OUT}')

    # Notification schedule for the promo-alerts Cron Worker + in-app bell.
    # A retailer-scoped refresh deliberately leaves alerts untouched.
    if retailer_filter:
        print('   Notification schedule unchanged (retailer-scoped refresh)')
    else:
        barcode_brand = load_barcode_brands()
        schedule = build_notification_schedule(promo_meta, all_products, barcode_brand)
        sched_path = Path('public/notification_schedule.json')
        sched_path.write_text(json.dumps(schedule, ensure_ascii=False, indent=2), encoding='utf-8')
        print(f'   Notification schedule -> {sched_path} ({len(schedule)} entries)')

    # update_dashboard.bat forwards this file's one line in its LINE status message.
    warn_path = Path('logs/promo_warnings.txt')
    warn_path.unlink(missing_ok=True)
    if later_failed:
        print(f'\n   WARNING: these later-year plans did not parse: {", ".join(later_failed)}')
        warn_path.parent.mkdir(exist_ok=True)
        warn_path.write_text(f'Warning: plan not loaded for {", ".join(later_failed)}', encoding='utf-8')
    if kept_stale:
        print()
        print(f'   WARNING: stale data kept for {", ".join(kept_stale)} — their sheets did not parse.')
        warn_path.parent.mkdir(exist_ok=True)
        warn_path.write_text(f'Warning: old data kept for {", ".join(kept_stale)} (sheet did not parse)', encoding='utf-8')

    if not all_products:
        print('   Tip: If all retailers were skipped, check PROMO_ROOT path and CONFIG header_row values.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Convert promotion plan workbooks to promo_data.js')
    parser.add_argument('--retailer', choices=sorted(CONFIG), help='Refresh only this retailer and preserve all others')
    args = parser.parse_args()
    main(args.retailer)
