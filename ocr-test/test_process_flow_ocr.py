"""Quick test: OCR the process validation PDF and extract process data with Claude."""
import json
import os
import sys
import time
import unicodedata
import base64

import boto3
import fitz  # PyMuPDF

def find_pdf():
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for entry in os.listdir(base):
        nfc = unicodedata.normalize('NFC', entry)
        if '송부용' in nfc:
            dirpath = os.path.join(base, entry)
            for f in os.listdir(dirpath):
                nfc_f = unicodedata.normalize('NFC', f)
                if 'PV-OTT' in nfc_f:
                    return os.path.join(dirpath, f)
    return None

def ocr_page_direct(runtime_client, png_bytes, endpoint_name, model='ocr'):
    """Call Upstage OCR directly using marketplace profile."""
    boundary = "----UpstageOCRBoundary"
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="model"\r\n\r\n'
        f"{model}\r\n"
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="document"; filename="page.png"\r\n'
        f"Content-Type: image/png\r\n\r\n"
    ).encode("utf-8") + png_bytes + f"\r\n--{boundary}--\r\n".encode("utf-8")

    content_type = f"multipart/form-data; boundary={boundary}"

    t0 = time.time()
    response = runtime_client.invoke_endpoint(
        EndpointName=endpoint_name,
        ContentType=content_type,
        Body=body,
    )
    elapsed = time.time() - t0

    result = json.loads(response["Body"].read())
    pages = result.get("pages", [])
    words = []
    full_text_parts = []

    for page in pages:
        for w in page.get("words", []):
            text = w.get("text", "")
            conf = w.get("confidence", 0)
            words.append({"text": text, "confidence": conf})
            full_text_parts.append(text)

    text = " ".join(full_text_parts)
    avg_conf = sum(w["confidence"] for w in words) / len(words) if words else 0

    return {
        "text": text,
        "word_count": len(words),
        "confidence": avg_conf,
        "elapsed": elapsed,
    }

def main():
    pdf_path = find_pdf()
    if not pdf_path:
        print("ERROR: PDF not found")
        return

    print(f"PDF: {unicodedata.normalize('NFC', pdf_path)}")
    print(f"Size: {os.path.getsize(pdf_path):,} bytes")

    output_dir = os.path.dirname(__file__)

    # Create SageMaker client with marketplace profile
    session = boto3.Session(profile_name=os.getenv('AWS_PROFILE_MARKETPLACE', 'marketplace'))
    runtime_client = session.client('sagemaker-runtime', region_name='us-east-1')
    endpoint_name = os.getenv('UPSTAGE_OCR_ENDPOINT', '')

    # Open PDF
    doc = fitz.open(pdf_path)
    total_pages = len(doc)
    print(f"\nTotal pages: {total_pages}")

    # OCR all pages
    print("\n=== Step 1: Upstage OCR ===")
    all_texts = []
    page_stats = []
    t_start = time.time()

    for i in range(total_pages):
        page = doc[i]
        # Render at 300 DPI
        mat = fitz.Matrix(300/72, 300/72)
        pix = page.get_pixmap(matrix=mat)
        png_bytes = pix.tobytes("png")

        result = ocr_page_direct(runtime_client, png_bytes, endpoint_name)
        all_texts.append(result["text"])
        page_stats.append({
            "page": i + 1,
            "chars": len(result["text"]),
            "words": result["word_count"],
            "confidence": round(result["confidence"], 4),
            "elapsed_sec": round(result["elapsed"], 2),
        })
        print(f"  Page {i+1}/{total_pages}: {len(result['text'])} chars, "
              f"conf={result['confidence']:.3f}, {result['elapsed']:.1f}s")

    total_elapsed = time.time() - t_start
    full_text = "\n\n".join(all_texts)
    avg_confidence = sum(s["confidence"] for s in page_stats) / len(page_stats)
    doc.close()

    print(f"\nOCR complete: {total_pages} pages, {len(full_text)} chars, "
          f"avg conf={avg_confidence:.3f}, {total_elapsed:.1f}s")

    # Save results
    ocr_text_path = os.path.join(output_dir, 'ocr_result_pv_ott_08.txt')
    with open(ocr_text_path, 'w', encoding='utf-8') as f:
        f.write(full_text)
    print(f"OCR text saved: {ocr_text_path}")

    stats_path = os.path.join(output_dir, 'ocr_page_stats.json')
    with open(stats_path, 'w', encoding='utf-8') as f:
        json.dump(page_stats, f, indent=2, ensure_ascii=False)
    print(f"Page stats saved: {stats_path}")

    # Step 2: Claude extraction
    print("\n=== Step 2: Claude Extraction ===")
    bedrock = boto3.Session(profile_name=os.getenv('AWS_PROFILE_DEMO', 'demo')).client(
        'bedrock-runtime', region_name='us-east-1'
    )

    sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'webapp', 'backend'))
    from webapp.backend.pipelines.process_flow import PROCESS_EXTRACTION_PROMPT

    prompt = PROCESS_EXTRACTION_PROMPT.format(ocr_text=full_text[:30000])
    print(f"Prompt length: {len(prompt)} chars (OCR text truncated to 30k)")

    response = bedrock.invoke_model(
        modelId='us.anthropic.claude-sonnet-4-6-20250514',
        contentType='application/json',
        accept='application/json',
        body=json.dumps({
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": 8000,
            "temperature": 0.1,
            "messages": [{"role": "user", "content": prompt}],
        }),
    )
    resp_body = json.loads(response["body"].read())
    raw_text = resp_body["content"][0]["text"]

    # Save raw response
    raw_path = os.path.join(output_dir, 'claude_raw_response.txt')
    with open(raw_path, 'w', encoding='utf-8') as f:
        f.write(raw_text)
    print(f"Raw Claude response saved: {raw_path}")

    # Parse JSON
    try:
        # Try to parse, handling potential markdown fences
        text = raw_text.strip()
        if text.startswith('```'):
            text = text.split('\n', 1)[1]
            text = text.rsplit('```', 1)[0]
        process_data = json.loads(text)
    except json.JSONDecodeError as e:
        print(f"JSON parse error: {e}")
        print("See raw response for debugging.")
        return

    # Save extracted data
    extract_path = os.path.join(output_dir, 'extracted_process_data.json')
    with open(extract_path, 'w', encoding='utf-8') as f:
        json.dump(process_data, f, ensure_ascii=False, indent=2)
    print(f"Extracted data saved: {extract_path}")

    # Print summary
    steps = process_data.get('steps', [])
    materials = process_data.get('materials', [])
    print(f"\n{'='*60}")
    print(f"Product: {process_data.get('product_name', '?')}")
    print(f"Document: {process_data.get('document_number', '?')}")
    print(f"Batch size: {process_data.get('batch_size', '?')}")
    print(f"Materials: {len(materials)}종")
    print(f"Steps: {len(steps)}단계")
    print(f"{'='*60}")

    print("\n--- Materials ---")
    for m in materials:
        print(f"  [{m.get('category','')}] {m.get('name','')} "
              f"| {m.get('spec','')} | {m.get('amount_per_tab','')} | {m.get('amount_per_batch','')}")

    print("\n--- Process Steps ---")
    for i, step in enumerate(steps):
        print(f"\n  Step {i+1}: {step.get('name', '?')}")
        print(f"    Equipment: {step.get('equipment', '?')}")
        params = step.get('parameters', {})
        if params:
            print(f"    Parameters:")
            for k, v in params.items():
                print(f"      - {k}: {v}")
        mat_in = step.get('materials_in', [])
        if mat_in:
            print(f"    Materials in: {', '.join(mat_in[:3])}{'...' if len(mat_in)>3 else ''}")
        mat_out = step.get('materials_out', '')
        if mat_out:
            print(f"    Materials out: {mat_out}")
        controls = step.get('controls', [])
        if controls:
            print(f"    Controls: {', '.join(controls)}")

if __name__ == '__main__':
    main()
