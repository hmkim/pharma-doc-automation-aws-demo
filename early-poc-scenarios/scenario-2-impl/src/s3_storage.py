"""
S3 스토리지 모듈
문서 업로드/다운로드 및 결과 XML 저장
"""

import os
import boto3
from botocore.exceptions import ClientError, NoCredentialsError

S3_BUCKET = os.environ.get("S3_BUCKET", "oo-pharm-poc-documents")
S3_PREFIX_INPUT = "scenario-2/input/"
S3_PREFIX_OUTPUT = "scenario-2/output/"
S3_PREFIX_PARSED = "scenario-2/parsed/"


def _get_client():
    return boto3.client("s3", region_name=os.environ.get("AWS_REGION", "us-east-1"))


def is_s3_available() -> bool:
    """S3 버킷 접근 가능 여부 확인"""
    try:
        client = _get_client()
        client.head_bucket(Bucket=S3_BUCKET)
        return True
    except (ClientError, NoCredentialsError):
        return False


def upload_file(local_path: str, s3_key: str = None, prefix: str = S3_PREFIX_INPUT) -> dict:
    """로컬 파일을 S3에 업로드"""
    if s3_key is None:
        s3_key = prefix + os.path.basename(local_path)
    try:
        client = _get_client()
        client.upload_file(local_path, S3_BUCKET, s3_key)
        return {
            "success": True,
            "bucket": S3_BUCKET,
            "key": s3_key,
            "s3_uri": f"s3://{S3_BUCKET}/{s3_key}",
        }
    except (ClientError, NoCredentialsError) as e:
        return {"success": False, "error": str(e)}


def upload_content(content: str, s3_key: str) -> dict:
    """문자열 콘텐츠를 S3에 업로드 (XML 결과 등)"""
    try:
        client = _get_client()
        client.put_object(
            Bucket=S3_BUCKET,
            Key=s3_key,
            Body=content.encode("utf-8"),
            ContentType="application/xml",
        )
        return {
            "success": True,
            "bucket": S3_BUCKET,
            "key": s3_key,
            "s3_uri": f"s3://{S3_BUCKET}/{s3_key}",
        }
    except (ClientError, NoCredentialsError) as e:
        return {"success": False, "error": str(e)}


def upload_input_document(local_path: str) -> dict:
    """입력 문서를 S3 input 경로에 업로드"""
    return upload_file(local_path, prefix=S3_PREFIX_INPUT)


def upload_xml_result(xml_content: str, filename: str) -> dict:
    """변환된 XML 결과를 S3 output 경로에 업로드"""
    s3_key = S3_PREFIX_OUTPUT + filename
    return upload_content(xml_content, s3_key)


def list_objects(prefix: str = S3_PREFIX_INPUT) -> list:
    """S3 경로의 파일 목록 조회"""
    try:
        client = _get_client()
        resp = client.list_objects_v2(Bucket=S3_BUCKET, Prefix=prefix)
        return [
            {"key": obj["Key"], "size": obj["Size"], "modified": str(obj["LastModified"])}
            for obj in resp.get("Contents", [])
        ]
    except (ClientError, NoCredentialsError):
        return []
