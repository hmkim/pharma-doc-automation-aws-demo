"""Analyze and compare OCR test results."""
import json
import os

RESULTS_PATH = '/path/to/pharma-ai-doc-automation-demo/ocr-test/results/ocr_test_results.json'

with open(RESULTS_PATH, 'r', encoding='utf-8') as f:
    results = json.load(f)


def print_separator(title):
    print(f"\n{'='*80}")
    print(f"  {title}")
    print(f"{'='*80}")


# ── 1. Summary table ──
print_separator("OCR TEST RESULTS SUMMARY")
print(f"\n{'Phase':8} {'Page':5} {'Label':20} {'Provider':20} {'Time(s)':8} {'Confidence':12} {'Text Len':10} {'Error':5}")
print("-" * 93)

for r in results:
    phase = r.get('phase', '')
    page = r.get('page', '')
    label = r.get('label', '')
    provider = r.get('provider', '')
    elapsed = r.get('elapsed_sec', '')
    error = 'YES' if r.get('error') else 'NO'

    if provider == 'upstage':
        conf = r.get('confidence', '')
        text_len = len(r.get('full_text', ''))
    elif provider == 'textract-text':
        conf = r.get('avg_confidence', '')
        text_len = len(r.get('full_text', ''))
    elif provider == 'textract-tables':
        conf = ''
        text_len = len(r.get('full_text', ''))
    else:
        conf = ''
        text_len = ''

    print(f"{phase:8} {str(page):5} {label:20} {provider:20} {str(elapsed):8} {str(conf):12} {str(text_len):10} {error:5}")


# ── 2. Upstage vs Textract text comparison ──
print_separator("UPSTAGE vs TEXTRACT TEXT COMPARISON")

# Group by (phase, page)
from collections import defaultdict
grouped = defaultdict(dict)
for r in results:
    key = (r['phase'], r['page'], r.get('label', ''))
    grouped[key][r['provider']] = r

for (phase, page, label), providers in sorted(grouped.items()):
    print(f"\n--- {phase} Page {page} ({label}) ---")

    up = providers.get('upstage', {})
    tx = providers.get('textract-text', {})

    up_text = up.get('full_text', '(no data)')
    tx_text = tx.get('full_text', '(no data)')

    print(f"\n  [Upstage OCR] confidence={up.get('confidence','N/A')}, time={up.get('elapsed_sec','N/A')}s")
    print(f"  Text ({len(up_text)} chars):")
    for line in up_text.split('\n')[:15]:
        print(f"    {line}")
    if up_text.count('\n') > 15:
        print(f"    ... ({up_text.count(chr(10)) - 15} more lines)")

    print(f"\n  [Textract] avg_conf={tx.get('avg_confidence','N/A')}%, time={tx.get('elapsed_sec','N/A')}s")
    print(f"  Text ({len(tx_text)} chars):")
    for line in tx_text.split('\n')[:15]:
        print(f"    {line}")
    if tx_text.count('\n') > 15:
        print(f"    ... ({tx_text.count(chr(10)) - 15} more lines)")

    # Textract tables
    tbl = providers.get('textract-tables', {})
    tables = tbl.get('tables', [])
    if tables:
        print(f"\n  [Textract TABLES] {len(tables)} table(s) detected")
        for i, t in enumerate(tables):
            cells = t.get('cells', [])
            if cells:
                max_row = max(c['row'] for c in cells)
                max_col = max(c['col'] for c in cells)
                print(f"    Table {i+1}: {max_row} rows x {max_col} cols ({len(cells)} cells)")


# ── 3. Ground truth comparison for key values ──
print_separator("GROUND TRUTH COMPARISON")

# Phase 3 Ground Truth values to check
ground_truth_phase3 = {
    'page6_가속시험총괄표': {
        'ST001': True,
        '40': True,      # 40°C
        '75': True,      # 75%RH
        'HDPE': True,
        '0.98': True,    # 확인시험 기준
        '1.02': True,
        '85': True,      # 용출시험 기준
        '0.2': True,     # 유연물질 기준
        '0.5': True,
        '100': True,
    },
    'page9_중간조건총괄표': {
        'ST001': True,
        '30': True,      # 30°C
        '65': True,      # 65%RH
        '12': True,      # 12개월
    },
}

for (phase, page, label), providers in sorted(grouped.items()):
    gt_key = f'page{page}_{label}'
    gt = ground_truth_phase3.get(gt_key)
    if not gt:
        continue

    print(f"\n--- {phase} Page {page} ({label}) ---")
    print(f"  Checking key values: {list(gt.keys())}")

    for prov_name in ['upstage', 'textract-text']:
        prov = providers.get(prov_name, {})
        text = prov.get('full_text', '')
        found = {}
        for val in gt:
            found[val] = val in text
        match_count = sum(found.values())
        total = len(found)
        print(f"  [{prov_name:15}] {match_count}/{total} matched: {found}")


# ── 4. Upstage page-level detail (words, bboxes) ──
print_separator("UPSTAGE DETAILED PAGE DATA (sample)")

for (phase, page, label), providers in sorted(grouped.items()):
    up = providers.get('upstage', {})
    pages = up.get('pages', [])
    if not pages:
        continue
    pg = pages[0]
    if isinstance(pg, dict):
        print(f"\n--- {phase} Page {page} ({label}) ---")
        print(f"  Page keys: {list(pg.keys())}")
        # Show words/elements if available
        for key in ['words', 'elements', 'tables', 'figures']:
            if key in pg:
                items = pg[key]
                if isinstance(items, list):
                    print(f"  [{key}]: {len(items)} items")
                    for item in items[:3]:
                        print(f"    {json.dumps(item, ensure_ascii=False)[:200]}")
        break  # Just show first example
