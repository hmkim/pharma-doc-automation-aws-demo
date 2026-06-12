"""Bedrock Data Automation (BDA) wrapper service.

Parses PDF/DOCX documents via BDA, returning structured text, tables, and figures.
References: sample-document-processing-with-amazon-bedrock-data-automation/
"""
import json
import time
import logging
from dataclasses import dataclass, field
from typing import Optional

import boto3

from webapp.backend.config import (
    BDA_REGION,
    BDA_POLL_INTERVAL,
    BDA_POLL_MAX_ATTEMPTS,
    S3_SESSION_BUCKET,
)

logger = logging.getLogger(__name__)

# Lazy singletons
_bda_client = None
_bda_runtime = None
_s3_client = None
_account_id: Optional[str] = None


def _get_bda_client():
    global _bda_client
    if _bda_client is None:
        _bda_client = boto3.client("bedrock-data-automation", region_name=BDA_REGION)
    return _bda_client


def _get_bda_runtime():
    global _bda_runtime
    if _bda_runtime is None:
        _bda_runtime = boto3.client("bedrock-data-automation-runtime", region_name=BDA_REGION)
    return _bda_runtime


def _get_s3():
    global _s3_client
    if _s3_client is None:
        _s3_client = boto3.client("s3", region_name=BDA_REGION)
    return _s3_client


def _get_account_id() -> str:
    global _account_id
    if _account_id is None:
        _account_id = boto3.client("sts", region_name=BDA_REGION).get_caller_identity()["Account"]
    return _account_id


def _read_s3_json(s3_uri: str) -> dict:
    """Read and parse JSON from an S3 URI (s3://bucket/key)."""
    parts = s3_uri.replace("s3://", "").split("/", 1)
    bucket, key = parts[0], parts[1]
    resp = _get_s3().get_object(Bucket=bucket, Key=key)
    return json.loads(resp["Body"].read().decode("utf-8"))


# --- Data classes for parsed results ---

@dataclass
class BDAText:
    text: str
    markdown: str = ""
    html: str = ""
    sub_type: str = ""  # TITLE, PARAGRAPH, etc.
    page_index: int = 0
    reading_order: int = 0


@dataclass
class BDATable:
    markdown: str
    html: str = ""
    csv: str = ""
    title: str = ""
    headers: list = field(default_factory=list)
    page_indices: list = field(default_factory=list)


@dataclass
class BDAFigure:
    summary: str = ""
    crop_image_s3_uris: list = field(default_factory=list)
    title: str = ""
    page_indices: list = field(default_factory=list)


@dataclass
class BDAPage:
    page_index: int = 0
    markdown: str = ""
    text: str = ""


@dataclass
class BDAResult:
    texts: list[BDAText] = field(default_factory=list)
    tables: list[BDATable] = field(default_factory=list)
    figures: list[BDAFigure] = field(default_factory=list)
    pages: list[BDAPage] = field(default_factory=list)
    full_markdown: str = ""
    raw: dict = field(default_factory=dict)


# --- Main service ---

def parse_document(session_id: str, s3_key: str) -> BDAResult:
    """Parse a document in S3 via BDA (synchronous wrapper around async API).

    Args:
        session_id: Session identifier for organizing output.
        s3_key: S3 key of the document within S3_SESSION_BUCKET.

    Returns:
        BDAResult with parsed texts, tables, figures.
    """
    runtime = _get_bda_runtime()
    account_id = _get_account_id()

    input_uri = f"s3://{S3_SESSION_BUCKET}/{s3_key}"
    output_uri = f"s3://{S3_SESSION_BUCKET}/sessions/{session_id}/bda-output/"
    profile_arn = f"arn:aws:bedrock:{BDA_REGION}:{account_id}:data-automation-profile/us.data-automation-v1"
    project_arn = f"arn:aws:bedrock:{BDA_REGION}:aws:data-automation-project/public-default"

    logger.info("BDA invoke: input=%s output=%s", input_uri, output_uri)

    response = runtime.invoke_data_automation_async(
        inputConfiguration={"s3Uri": input_uri},
        outputConfiguration={"s3Uri": output_uri},
        dataAutomationConfiguration={
            "dataAutomationProjectArn": project_arn,
            "stage": "LIVE",
        },
        dataAutomationProfileArn=profile_arn,
    )
    invocation_arn = response["invocationArn"]
    logger.info("BDA job started: %s", invocation_arn)

    # Poll for completion
    status_response = _wait_for_completion(runtime, invocation_arn)

    # Parse results from S3
    return _parse_output(status_response)


def get_parse_progress(runtime, invocation_arn: str) -> dict:
    """Get current BDA job status without waiting."""
    resp = runtime.get_data_automation_status(invocationArn=invocation_arn)
    return {
        "status": resp["status"],
        "duration": resp.get("jobDurationInSeconds"),
    }


def _wait_for_completion(runtime, invocation_arn: str) -> dict:
    """Poll BDA job until completion or timeout."""
    for attempt in range(BDA_POLL_MAX_ATTEMPTS):
        response = runtime.get_data_automation_status(invocationArn=invocation_arn)
        status = response["status"]
        duration = response.get("jobDurationInSeconds", 0)
        logger.info("BDA poll #%d: status=%s duration=%ss", attempt + 1, status, duration)

        if status == "Success":
            return response
        if status in ("ServiceError", "ClientError"):
            raise RuntimeError(f"BDA job failed: {status} - {response}")

        time.sleep(BDA_POLL_INTERVAL)

    raise TimeoutError(
        f"BDA job timed out after {BDA_POLL_MAX_ATTEMPTS * BDA_POLL_INTERVAL}s"
    )


def _parse_output(status_response: dict) -> BDAResult:
    """Parse BDA output from S3 into structured BDAResult."""
    output_s3_uri = status_response["outputConfiguration"]["s3Uri"]
    job_metadata = _read_s3_json(output_s3_uri)

    # Get standard output path from first segment
    segments = job_metadata.get("output_metadata", [{}])[0].get("segment_metadata", [])
    if not segments:
        raise ValueError("BDA returned no output segments")

    standard_output_path = segments[0].get("standard_output_path")
    if not standard_output_path:
        raise ValueError("BDA returned no standard_output_path")

    standard_output = _read_s3_json(standard_output_path)

    # Build result
    result = BDAResult(raw=standard_output)

    # Full document markdown
    doc_repr = standard_output.get("document", {}).get("representation", {})
    result.full_markdown = doc_repr.get("markdown", doc_repr.get("text", ""))

    # Pages
    for page in standard_output.get("pages", []):
        repr_ = page.get("representation", {})
        result.pages.append(BDAPage(
            page_index=page.get("page_index", 0),
            markdown=repr_.get("markdown", ""),
            text=repr_.get("text", ""),
        ))

    # Elements (entities)
    for elem in standard_output.get("elements", []):
        elem_type = elem.get("type", "")
        repr_ = elem.get("representation", {})

        if elem_type == "TEXT":
            result.texts.append(BDAText(
                text=repr_.get("text", ""),
                markdown=repr_.get("markdown", ""),
                html=repr_.get("html", ""),
                sub_type=elem.get("sub_type", ""),
                page_index=elem.get("page_indices", [0])[0] if elem.get("page_indices") else 0,
                reading_order=elem.get("reading_order", 0),
            ))
        elif elem_type == "TABLE":
            result.tables.append(BDATable(
                markdown=repr_.get("markdown", ""),
                html=repr_.get("html", ""),
                csv=repr_.get("csv", ""),
                title=elem.get("title", ""),
                headers=elem.get("headers", []),
                page_indices=elem.get("page_indices", []),
            ))
        elif elem_type == "FIGURE":
            result.figures.append(BDAFigure(
                summary=elem.get("summary", repr_.get("text", "")),
                crop_image_s3_uris=elem.get("crop_images", []),
                title=elem.get("title", ""),
                page_indices=elem.get("page_indices", []),
            ))

    logger.info(
        "BDA parsed: %d texts, %d tables, %d figures, %d pages",
        len(result.texts), len(result.tables), len(result.figures), len(result.pages),
    )
    return result
