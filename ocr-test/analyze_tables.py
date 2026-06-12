"""Analyze Textract table detection results in detail."""
import json
from collections import defaultdict

RESULTS_PATH = '/path/to/pharma-ai-doc-automation-demo/ocr-test/results/ocr_test_results.json'

with open(RESULTS_PATH, 'r', encoding='utf-8') as f:
    results = json.load(f)

# Focus on textract-tables results
for r in results:
    if r['provider'] != 'textract-tables':
        continue

    phase = r['phase']
    page = r['page']
    label = r.get('label', '')
    tables = r.get('tables', [])

    print(f"\n{'='*70}")
    print(f"{phase} Page {page} ({label}) - Textract TABLES")
    print(f"{'='*70}")

    for i, table in enumerate(tables):
        cells = table.get('cells', [])
        if not cells:
            continue

        max_row = max(c['row'] for c in cells)
        max_col = max(c['col'] for c in cells)
        print(f"\n  Table {i+1}: {max_row} rows x {max_col} cols")

        # Build grid
        grid = {}
        for c in cells:
            grid[(c['row'], c['col'])] = c['text']

        # Print table
        for row in range(1, min(max_row + 1, 16)):  # Show up to 15 rows
            row_data = []
            for col in range(1, max_col + 1):
                cell_text = grid.get((row, col), '')
                row_data.append(cell_text[:20].ljust(20))
            print(f"  R{row:02d}| {'| '.join(row_data)}")

        if max_row > 15:
            print(f"  ... ({max_row - 15} more rows)")
