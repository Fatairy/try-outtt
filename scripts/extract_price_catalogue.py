"""Extract a private project-price seed; never print source text or amounts.

Run with Python 3.9+. Output JSON/CSV contain original private source content.
The safe summary contains aggregate validation and completeness counts only.
"""
from pathlib import Path
from decimal import Decimal, ROUND_HALF_UP
from collections import Counter
import argparse
import csv
import hashlib
import json
import re

DATA_DIR = Path('/Users/omarelfatairy/Desktop/My Computer/D/Mechatum/Challenge A Dataset')
OUTPUT_DIR = Path(__file__).resolve().parent
SOURCE_CONFIG = [
    ('Angebot AN24-0305.D84', 'cp1252', 'Angebot_AN24-0305'),
    ('StBALV23040.D84', 'cp850', 'StBALV23040'),
    ('StBALV23040.D86', 'cp850', 'StBALV23040'),
    ('[ORT_024] LV24069.D86', 'cp850', 'LV24069'),
]


def dec_string(value):
    return format(value, 'f')


def fixed_number(raw, scale):
    value = raw.strip()
    if not value or not re.fullmatch(r'[+-]?\d+', value):
        raise ValueError('Missing or malformed numeric fixed-width field')
    return Decimal(value).scaleb(-scale)


def unit_price(line):
    # GAEB EP is a ten-digit cent field plus an optional tenth-cent digit.
    # Blank optional digit means zero; dropping it would change scale.
    cents = line[12:22]
    tenth_cent = line[22:23]
    sign = line[11:12]
    if not cents.isdigit() or (tenth_cent != ' ' and not tenth_cent.isdigit()):
        raise ValueError('Malformed unit-price field')
    if sign not in (' ', '+', '-'):
        raise ValueError('Malformed unit-price sign')
    value = Decimal(cents).scaleb(-2) + Decimal(tenth_cent.strip() or '0').scaleb(-3)
    return -value if sign == '-' else value


def total_price(line):
    sign = line[23:24]
    if sign not in (' ', '+', '-'):
        raise ValueError('Malformed total-price sign')
    value = fixed_number(line[24:36], 2)
    return -value if sign == '-' else value


def oz_parts(raw, mask):
    if len(raw) != 9 or len(mask) != 9:
        raise ValueError('Unsupported OZ width')
    result = []
    offset = 0
    for match in re.finditer(r'(.)\1*', mask):
        width = len(match.group())
        token = raw[offset:offset + width].strip()
        offset += width
        if not token:
            continue
        result.append(str(int(token)) if token.isdigit() else token)
    return result


def fresh_item(raw):
    return {'oz_raw': raw, 'item21': None, 'price23': None,
            'short_lines': [], 'long_lines': [], 'text_record_numbers': [],
            'subdescriptions': [], 'text_complements': [], 'active_subdescription': None}


def parse_source(filename, encoding, project_key, data_dir):
    path = data_dir / filename
    blob = path.read_bytes()
    lines = blob.decode(encoding).splitlines()
    assert all(len(line) == 80 for line in lines)
    assert all(int(line[74:80]) == i + 1 for i, line in enumerate(lines))
    header = next(line for line in lines if line[:2] == '00')
    phase, mask = header[10:12], header[62:71]
    assert phase == path.suffix[-2:] and header[71:73] == '90'
    currency_rows = [line for line in lines if line[:2] == '08']
    assert len(currency_rows) == 1
    currency_raw = currency_rows[0][2:8].strip()
    currency = 'EUR' if currency_raw.upper() in ('EUR', 'EURO') else None
    source_meta = {'filename': filename, 'sha256': hashlib.sha256(blob).hexdigest(),
                   'gaeb_phase': phase, 'gaeb_edition': '90', 'text_encoding': encoding,
                   'currency_record_number': int(currency_rows[0][74:80]),
                   'currency_code_raw': currency_raw, 'currency': currency,
                   'price_date': None,
                   'price_date_status': 'No unambiguous price valuation date extracted; filename year and export metadata are not substituted.'}
    items = {}
    active = None
    unassigned_text_count = 0
    for line in lines:
        kind = line[:2]
        number = int(line[74:80])
        if kind in ('20', '31', '32', '33', '41', '42', '99', 'T0', 'T1', 'T9', '11', '12'):
            active = None
        if kind in ('21', '23'):
            raw = line[2:11]
            item = items.setdefault(raw, fresh_item(raw))
            if item['item21' if kind == '21' else 'price23'] is not None:
                raise ValueError('Duplicate item/price record for same raw OZ')
            item['item21' if kind == '21' else 'price23'] = line
            active = item
            active['active_subdescription'] = None
        elif kind == '24' and active is not None:
            sub = {'header_payload_raw': line[2:74].rstrip(),
                   'header_record_number': number, 'short_lines': [], 'long_lines': [],
                   'text_record_numbers': []}
            active['subdescriptions'].append(sub)
            active['active_subdescription'] = sub
        elif kind in ('25', '26'):
            if active is None:
                unassigned_text_count += 1
                continue
            target = active['active_subdescription'] or active
            target['short_lines' if kind == '25' else 'long_lines'].append(line[2:74].rstrip())
            target['text_record_numbers'].append(number)
        elif kind == '28' and active is not None:
            active['text_complements'].append({'record_number': number,
                                              'source_payload_raw': line[2:74].rstrip()})
    rows = []
    for raw, item in items.items():
        price = item['price23']
        if price is None:
            continue
        item_line = item['item21']
        qty_from_price = fixed_number(price[37:48], 3) if price[37:48].strip() else None
        qty = fixed_number(item_line[23:34], 3) if item_line else qty_from_price
        unit = item_line[34:38].strip() if item_line else ''
        flags = item_line[11:14] if item_line else None
        ep, gp = unit_price(price), total_price(price)
        source_ref = dict(source_meta)
        source_ref.update({'item_record_number': int(item_line[74:80]) if item_line else None,
                           'price_record_number': int(price[74:80]),
                           'short_text_record_numbers': [n for n in item['text_record_numbers'] if lines[n-1][:2] == '25'],
                           'long_text_record_numbers': [n for n in item['text_record_numbers'] if lines[n-1][:2] == '26'],
                           'raw_numeric_fields': {'ep_sign': price[11:12], 'ep_cents': price[12:22],
                                                  'ep_tenth_cent': price[22:23], 'gp_sign': price[23:24],
                                                  'gp': price[24:36], 'qty_price_record': price[37:48],
                                                  'qty_item_record': item_line[23:34] if item_line else None},
                           'raw_unit_field': item_line[34:38] if item_line else None})
        if item_line is not None and qty_from_price is not None:
            assert qty == qty_from_price
        arithmetic = None
        if qty is not None:
            arithmetic = (qty * ep).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP) == gp
        parts = oz_parts(raw, mask)
        short_text = '\n'.join(item['short_lines']).strip()
        long_text = '\n'.join(item['long_lines']).strip()
        row = {'catalogue_id': project_key + ':' + '.'.join(parts),
               'source_project_key': project_key, 'oz': '.'.join(parts), 'oz_parts': parts,
               'oz_raw': raw, 'oz_mask': mask, 'unit': unit,
               'quantity': dec_string(qty) if qty is not None else None,
               'unit_price': dec_string(ep), 'total_price': dec_string(gp),
               'currency': currency, 'price_date': None,
               'short_description': short_text, 'long_description': long_text,
               'description_scope': 'bid_text_only_completeness_not_confirmed' if phase == '84' else 'source_position_text',
               'subdescriptions': item['subdescriptions'], 'text_complements': item['text_complements'],
               'item_type_flags': flags, 'qty_ep_matches_gp_to_cent': arithmetic,
               'source_phases': [phase], 'sources': [source_ref], 'review_status': None,
               'review_reasons': [], 'benchmark_status': 'project_price_observation_not_market_benchmark'}
        rows.append(row)
    return rows, {'filename': filename, 'phase': phase, 'price_rows': len(rows),
                  'item21_count': sum(line[:2] == '21' for line in lines),
                  'unassigned_global_text_records': unassigned_text_count,
                  'explicit_currency': currency, 'text_encoding': encoding,
                  'framing_and_numbering_verified': True}


def annotate_review(row):
    reasons = []
    if not row['unit']:
        reasons.append('missing_source_unit_do_not_infer')
    if row['quantity'] is None:
        reasons.append('quantity_unavailable')
    elif Decimal(row['quantity']) <= 0:
        reasons.append('zero_or_negative_scope_requires_context_review')
    if not row['short_description'] and not row['long_description']:
        reasons.append('position_description_unavailable')
    if row['description_scope'] == 'bid_text_only_completeness_not_confirmed':
        reasons.append('bid_only_description_may_be_incomplete')
    if row['subdescriptions']:
        reasons.append('composite_subdescriptions_require_matching_review')
    if row['text_complements']:
        reasons.append('source_text_complements_require_matching_review')
    if row['qty_ep_matches_gp_to_cent'] is False:
        reasons.append('arithmetic_mismatch_check_scope_or_rounding')
    if row['currency'] is None:
        reasons.append('currency_not_unambiguously_recognized')
    row['review_reasons'] = reasons
    row['review_status'] = 'needs_review' if reasons else 'ready'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir', type=Path, default=DATA_DIR)
    parser.add_argument('--output-dir', type=Path, default=OUTPUT_DIR)
    arguments = parser.parse_args()
    output_dir = arguments.output_dir.resolve()
    rows_by_file, validations = {}, []
    for name, encoding, project_key in SOURCE_CONFIG:
        rows, validation = parse_source(name, encoding, project_key, arguments.data_dir)
        rows_by_file[name] = rows
        validations.append(validation)
    bid = {r['oz_raw']: r for r in rows_by_file['StBALV23040.D84']}
    award = {r['oz_raw']: r for r in rows_by_file['StBALV23040.D86']}
    assert len(bid) == len(award) == 249 and bid.keys() == award.keys()
    for raw, row in award.items():
        duplicate = bid[raw]
        assert Decimal(row['unit_price']) == Decimal(duplicate['unit_price'])
        assert Decimal(row['total_price']) == Decimal(duplicate['total_price'])
        assert row['currency'] == duplicate['currency']
        row['sources'].extend(duplicate['sources'])
        row['source_phases'] = ['84', '86']
    rows = (rows_by_file['Angebot AN24-0305.D84']
            + rows_by_file['StBALV23040.D86']
            + rows_by_file['[ORT_024] LV24069.D86'])
    assert len(rows) == 720
    assert len({r['catalogue_id'] for r in rows}) == len(rows)
    for row in rows:
        annotate_review(row)
    summary = {'output_rows': len(rows), 'input_price_rows': sum(v['price_rows'] for v in validations),
               'known_duplicate_rows_merged': 249,
               'status_counts': dict(Counter(r['review_status'] for r in rows)),
               'review_reason_counts': dict(Counter(reason for r in rows for reason in r['review_reasons'])),
               'by_project': {key: {'rows': len([r for r in rows if r['source_project_key'] == key]),
                                     'statuses': dict(Counter(r['review_status'] for r in rows if r['source_project_key'] == key))}
                              for key in sorted({r['source_project_key'] for r in rows})},
               'blank_units': sum(not r['unit'] for r in rows),
               'zero_quantities': sum(r['quantity'] is not None and Decimal(r['quantity']) == 0 for r in rows),
               'unit_price_nonzero': sum(Decimal(r['unit_price']) != 0 for r in rows),
               'currency_counts': dict(Counter(r['currency'] or 'unknown' for r in rows)),
               'price_dates_available': sum(r['price_date'] is not None for r in rows),
               'description_counts': {'short_present': sum(bool(r['short_description']) for r in rows),
                                      'long_present': sum(bool(r['long_description']) for r in rows),
                                      'both_absent': sum(not r['short_description'] and not r['long_description'] for r in rows)},
               'arithmetic_checks': {'pass': sum(r['qty_ep_matches_gp_to_cent'] is True for r in rows),
                                     'fail': sum(r['qty_ep_matches_gp_to_cent'] is False for r in rows),
                                     'not_available': sum(r['qty_ep_matches_gp_to_cent'] is None for r in rows)},
               'source_validations': validations,
               'privacy': 'CSV/JSON contain original private project data. Do not commit or upload. Summary contains counts only.',
               'meaning_of_ready': 'Source fields present and basic extraction checks passed; not expert-approved prices or market benchmarks.',
               'limitations': ['No market price date inferred from project names or export headers.',
                               'Missing units retained as blank; no guessed descriptions or units.',
                               'Only known matched StBALV bid/award pair merged; no speculative cross-project deduplication.',
                               'Official GAEB1990 column specification not obtained; public primary-author record definitions and independent cross-format/record checks used.']}
    payload = {'schema_version': 1, 'catalogue_type': 'private_project_price_observations',
               'decimal_encoding': 'All quantities and prices are exact decimal strings; currency from source record08 only.',
               'source_content_private': True, 'rows': rows}
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / 'price_catalogue.json').write_text(json.dumps(payload, indent=2, ensure_ascii=False) + '\n')
    fieldnames = ['catalogue_id', 'source_project_key', 'oz', 'oz_raw', 'oz_mask', 'unit', 'quantity',
                  'unit_price', 'total_price', 'currency', 'price_date', 'short_description', 'long_description',
                  'description_scope', 'item_type_flags', 'review_status', 'review_reasons',
                  'qty_ep_matches_gp_to_cent', 'benchmark_status', 'source_phases', 'sources',
                  'subdescriptions', 'text_complements']
    with (output_dir / 'price_catalogue.csv').open('w', newline='', encoding='utf-8-sig') as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction='ignore')
        writer.writeheader()
        for row in rows:
            value = dict(row)
            for key in ['review_reasons', 'source_phases', 'sources', 'subdescriptions', 'text_complements']:
                value[key] = json.dumps(row[key], ensure_ascii=False)
            writer.writerow(value)
    (output_dir / 'safe_summary.json').write_text(json.dumps(summary, indent=2, ensure_ascii=False) + '\n')
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
