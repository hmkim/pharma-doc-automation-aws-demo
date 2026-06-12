"""
Phase 2-3 Document OCR 비교 테스트 스크립트
- Upstage Document OCR (SageMaker)
- Amazon Textract
- (BDA는 S3 업로드 필요하므로 별도 진행)

테스트 대상 페이지:
  Phase 2 (공정밸리데이션):
    - Page 7 (idx 6): 제조 공정 흐름도 (다이어그램 + 텍스트)
    - Page 9 (idx 8): 원료의약품 및 그 분량 테이블
    - Page 11 (idx 10): 공정별 파라미터 상세 테이블
  Phase 3 (안정성결과보고서):
    - Page 6 (idx 5): 안정성시험 총괄표 - 가속 ST001 (소수점 수치 핵심)
    - Page 9 (idx 8): 중간조건시험 총괄표 ST001
"""
import json
import os
import sys
import time
import unicodedata
import fitz  # PyMuPDF
import boto3

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULTS_DIR = os.path.join(BASE_DIR, 'ocr-test', 'results')
REGION = 'us-east-1'

# SageMaker endpoint for Upstage Document OCR
UPSTAGE_ENDPOINT = os.getenv('UPSTAGE_OCR_ENDPOINT', '')

# Test pages (0-indexed)
TEST_PAGES = {
    'phase2': {
        'pdf_keyword': 'PV-OTT',
        'pages': [6, 8, 10],  # Page 7, 9, 11
        'labels': ['공정흐름도', '원료테이블', '파라미터테이블'],
    },
    'phase3': {
        'pdf_keyword': '안정성결과보고서',
        'pages': [5, 8],  # Page 6, 9
        'labels': ['가속시험총괄표', '중간조건총괄표'],
    },
}

os.makedirs(RESULTS_DIR, exist_ok=True)


def find_pdf(keyword):
    """Find PDF path by keyword (handles NFD/NFC normalization)."""
    for root, dirs, files in os.walk(BASE_DIR):
        for f in files:
            nfc = unicodedata.normalize('NFC', f)
            if keyword in nfc and f.endswith('.pdf'):
                return os.path.join(root, f)
    return None


def pdf_page_to_png(pdf_path, page_idx, dpi=300):
    """Convert a PDF page to PNG bytes at given DPI."""
    doc = fitz.open(pdf_path)
    page = doc[page_idx]
    mat = fitz.Matrix(dpi / 72, dpi / 72)
    pix = page.get_pixmap(matrix=mat)
    img_bytes = pix.tobytes("png")
    doc.close()
    return img_bytes


# ──────────────────────────────────────────────
# Upstage Document OCR via SageMaker
# ──────────────────────────────────────────────
def _build_upstage_multipart(image_bytes, model='ocr'):
    """Build multipart/form-data body for Upstage SageMaker endpoint."""
    boundary = '----FormBoundary7MA4YWxkTrZu0gW'
    body = (
        f'--{boundary}\r\n'
        f'Content-Disposition: form-data; name="model"\r\n\r\n'
        f'{model}\r\n'
        f'--{boundary}\r\n'
        f'Content-Disposition: form-data; name="document"; filename="page.png"\r\n'
        f'Content-Type: image/png\r\n\r\n'
    ).encode('utf-8') + image_bytes + f'\r\n--{boundary}--\r\n'.encode('utf-8')
    content_type = f'multipart/form-data; boundary={boundary}'
    return body, content_type


def test_upstage_ocr(image_bytes, label=""):
    """Call Upstage Document OCR SageMaker endpoint."""
    runtime = boto3.client('sagemaker-runtime', region_name=REGION)

    print(f"  [Upstage] Calling endpoint '{UPSTAGE_ENDPOINT}' for {label}...")
    print(f"  [Upstage] Image size: {len(image_bytes):,} bytes")

    body, content_type = _build_upstage_multipart(image_bytes, model='ocr')

    start = time.time()
    try:
        response = runtime.invoke_endpoint(
            EndpointName=UPSTAGE_ENDPOINT,
            ContentType=content_type,
            Body=body,
        )
        elapsed = time.time() - start
        result_body = response['Body'].read()
        result = json.loads(result_body)

        # Extract text
        full_text = result.get('text', '')
        confidence = result.get('confidence', 0)
        pages = result.get('pages', [])

        print(f"  [Upstage] Response in {elapsed:.1f}s, confidence: {confidence}")
        print(f"  [Upstage] Text length: {len(full_text)} chars, pages: {len(pages)}")
        print(f"  [Upstage] Preview: {full_text[:200]}")

        return {
            'provider': 'upstage',
            'label': label,
            'elapsed_sec': round(elapsed, 2),
            'full_text': full_text,
            'confidence': confidence,
            'pages': pages,
            'raw_keys': list(result.keys()),
            'error': None,
        }
    except Exception as e:
        elapsed = time.time() - start
        print(f"  [Upstage] ERROR after {elapsed:.1f}s: {e}")
        return {
            'provider': 'upstage',
            'label': label,
            'elapsed_sec': round(elapsed, 2),
            'full_text': '',
            'error': str(e),
        }


# ──────────────────────────────────────────────
# Amazon Textract
# ──────────────────────────────────────────────
def test_textract_text(image_bytes, label=""):
    """Call Textract DetectDocumentText."""
    client = boto3.client('textract', region_name=REGION)

    print(f"  [Textract-Text] Calling DetectDocumentText for {label}...")

    start = time.time()
    try:
        response = client.detect_document_text(
            Document={'Bytes': image_bytes}
        )
        elapsed = time.time() - start

        lines = []
        for block in response.get('Blocks', []):
            if block['BlockType'] == 'LINE':
                lines.append({
                    'text': block['Text'],
                    'confidence': block.get('Confidence', 0),
                })

        full_text = '\n'.join(l['text'] for l in lines)
        avg_conf = sum(l['confidence'] for l in lines) / len(lines) if lines else 0

        print(f"  [Textract-Text] {len(lines)} lines, avg confidence: {avg_conf:.1f}%, {elapsed:.1f}s")

        return {
            'provider': 'textract-text',
            'label': label,
            'elapsed_sec': round(elapsed, 2),
            'lines': lines,
            'full_text': full_text,
            'avg_confidence': round(avg_conf, 2),
            'error': None,
        }
    except Exception as e:
        elapsed = time.time() - start
        print(f"  [Textract-Text] ERROR after {elapsed:.1f}s: {e}")
        return {
            'provider': 'textract-text',
            'label': label,
            'elapsed_sec': round(elapsed, 2),
            'error': str(e),
        }


def test_textract_tables(image_bytes, label=""):
    """Call Textract AnalyzeDocument with TABLES feature."""
    client = boto3.client('textract', region_name=REGION)

    print(f"  [Textract-Tables] Calling AnalyzeDocument(TABLES) for {label}...")

    start = time.time()
    try:
        response = client.analyze_document(
            Document={'Bytes': image_bytes},
            FeatureTypes=['TABLES'],
        )
        elapsed = time.time() - start

        blocks_map = {b['Id']: b for b in response.get('Blocks', [])}

        # Extract lines
        lines = []
        for block in response.get('Blocks', []):
            if block['BlockType'] == 'LINE':
                lines.append(block['Text'])

        # Extract tables
        tables = []
        for block in response.get('Blocks', []):
            if block['BlockType'] == 'TABLE':
                table_cells = []
                for rel in block.get('Relationships', []):
                    if rel['Type'] == 'CHILD':
                        for cell_id in rel['Ids']:
                            cell = blocks_map.get(cell_id, {})
                            if cell.get('BlockType') == 'CELL':
                                cell_text = ''
                                for cr in cell.get('Relationships', []):
                                    if cr['Type'] == 'CHILD':
                                        for word_id in cr['Ids']:
                                            word = blocks_map.get(word_id, {})
                                            if word.get('BlockType') == 'WORD':
                                                cell_text += word.get('Text', '') + ' '
                                table_cells.append({
                                    'row': cell.get('RowIndex', 0),
                                    'col': cell.get('ColumnIndex', 0),
                                    'text': cell_text.strip(),
                                    'confidence': cell.get('Confidence', 0),
                                })
                tables.append({
                    'cell_count': len(table_cells),
                    'cells': table_cells,
                })

        print(f"  [Textract-Tables] {len(tables)} tables detected, {len(lines)} lines, {elapsed:.1f}s")

        return {
            'provider': 'textract-tables',
            'label': label,
            'elapsed_sec': round(elapsed, 2),
            'tables': tables,
            'line_count': len(lines),
            'full_text': '\n'.join(lines),
            'error': None,
        }
    except Exception as e:
        elapsed = time.time() - start
        print(f"  [Textract-Tables] ERROR after {elapsed:.1f}s: {e}")
        return {
            'provider': 'textract-tables',
            'label': label,
            'elapsed_sec': round(elapsed, 2),
            'error': str(e),
        }


# ──────────────────────────────────────────────
# Main runner
# ──────────────────────────────────────────────
def run_tests(providers=None):
    """Run OCR tests on selected pages.

    Args:
        providers: list of providers to test. Default: all.
                   Options: 'upstage', 'textract-text', 'textract-tables'
    """
    if providers is None:
        providers = ['upstage', 'textract-text', 'textract-tables']

    all_results = []

    for phase, config in TEST_PAGES.items():
        pdf_path = find_pdf(config['pdf_keyword'])
        if not pdf_path:
            print(f"ERROR: PDF not found for {phase} (keyword: {config['pdf_keyword']})")
            continue

        print(f"\n{'='*70}")
        print(f"Phase: {phase} | PDF: {os.path.basename(pdf_path)}")
        print(f"{'='*70}")

        for page_idx, label in zip(config['pages'], config['labels']):
            print(f"\n--- Page {page_idx+1} ({label}) ---")

            # Convert page to image
            img_bytes = pdf_page_to_png(pdf_path, page_idx, dpi=300)
            print(f"  Image: {len(img_bytes):,} bytes (300 DPI)")

            # Save image for reference
            img_path = os.path.join(RESULTS_DIR, f'{phase}_p{page_idx+1}_{label}.png')
            with open(img_path, 'wb') as f:
                f.write(img_bytes)

            # Run each provider
            if 'upstage' in providers:
                r = test_upstage_ocr(img_bytes, label)
                all_results.append({'phase': phase, 'page': page_idx+1, **r})

            if 'textract-text' in providers:
                r = test_textract_text(img_bytes, label)
                all_results.append({'phase': phase, 'page': page_idx+1, **r})

            if 'textract-tables' in providers:
                r = test_textract_tables(img_bytes, label)
                all_results.append({'phase': phase, 'page': page_idx+1, **r})

    # Save all results
    results_path = os.path.join(RESULTS_DIR, 'ocr_test_results.json')
    with open(results_path, 'w', encoding='utf-8') as f:
        json.dump(all_results, f, ensure_ascii=False, indent=2, default=str)

    print(f"\n\nResults saved to: {results_path}")
    print(f"Total tests: {len(all_results)}")

    return all_results


if __name__ == '__main__':
    # Parse CLI args for selective provider testing
    providers = sys.argv[1:] if len(sys.argv) > 1 else None
    run_tests(providers)
