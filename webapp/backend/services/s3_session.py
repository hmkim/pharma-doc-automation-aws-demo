"""S3-backed session storage for Lambda deployment."""
import uuid
from typing import Optional

import boto3
from botocore.exceptions import ClientError


class S3SessionManager:
    """Manages session data stored in S3.

    All session data lives under the prefix ``sessions/{session_id}/``.
    """

    def __init__(self, bucket_name: str):
        self._bucket = bucket_name
        self._s3 = boto3.client("s3")

    # ------------------------------------------------------------------
    # Session lifecycle
    # ------------------------------------------------------------------

    def create_session(self) -> str:
        """Create a new session and return its ID."""
        session_id = uuid.uuid4().hex[:12]
        # Write a sentinel object so the "session" is visible
        self._s3.put_object(
            Bucket=self._bucket,
            Key=f"sessions/{session_id}/.session",
            Body=b"",
        )
        return session_id

    def session_exists(self, session_id: str) -> bool:
        """Return True if the session sentinel object exists."""
        try:
            self._s3.head_object(
                Bucket=self._bucket,
                Key=f"sessions/{session_id}/.session",
            )
            return True
        except ClientError:
            return False

    def delete_session(self, session_id: str) -> None:
        """Delete all objects belonging to a session."""
        prefix = f"sessions/{session_id}/"
        paginator = self._s3.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=self._bucket, Prefix=prefix):
            objects = [{"Key": obj["Key"]} for obj in page.get("Contents", [])]
            if objects:
                self._s3.delete_objects(
                    Bucket=self._bucket,
                    Delete={"Objects": objects},
                )

    # ------------------------------------------------------------------
    # Object I/O
    # ------------------------------------------------------------------

    def _key(self, session_id: str, filename: str) -> str:
        return f"sessions/{session_id}/{filename}"

    def put_file(self, session_id: str, key: str, data: bytes) -> None:
        """Upload bytes to S3 under the session prefix."""
        self._s3.put_object(
            Bucket=self._bucket,
            Key=self._key(session_id, key),
            Body=data,
        )

    def get_file(self, session_id: str, key: str) -> bytes:
        """Download bytes from S3. Raises KeyError if not found."""
        try:
            resp = self._s3.get_object(
                Bucket=self._bucket,
                Key=self._key(session_id, key),
            )
            return resp["Body"].read()
        except ClientError as exc:
            if exc.response["Error"]["Code"] in ("NoSuchKey", "404"):
                raise KeyError(f"s3://{self._bucket}/{self._key(session_id, key)}")
            raise

    def object_exists(self, session_id: str, key: str) -> bool:
        """Return True if the object exists in S3."""
        try:
            self._s3.head_object(
                Bucket=self._bucket,
                Key=self._key(session_id, key),
            )
            return True
        except ClientError:
            return False

    def list_files(self, session_id: str, prefix: str = "") -> list[str]:
        """List object keys (relative to session prefix) matching an optional sub-prefix."""
        full_prefix = f"sessions/{session_id}/{prefix}"
        paginator = self._s3.get_paginator("list_objects_v2")
        keys = []
        for page in paginator.paginate(Bucket=self._bucket, Prefix=full_prefix):
            for obj in page.get("Contents", []):
                # Strip the session prefix to return relative keys
                rel = obj["Key"][len(f"sessions/{session_id}/"):]
                keys.append(rel)
        return keys

    # ------------------------------------------------------------------
    # Presigned URLs
    # ------------------------------------------------------------------

    def upload_presigned_url(
        self,
        session_id: str,
        filename: str,
        expires_in: int = 300,
        content_type: Optional[str] = None,
    ) -> dict:
        """Generate a presigned PUT URL for direct client-to-S3 upload.

        Returns:
            {"url": str, "key": str}
        """
        key = self._key(session_id, filename)
        params: dict = {"Bucket": self._bucket, "Key": key}
        if content_type:
            params["ContentType"] = content_type
        url = self._s3.generate_presigned_url(
            "put_object",
            Params=params,
            ExpiresIn=expires_in,
        )
        return {"url": url, "key": key}

    def download_presigned_url(
        self,
        session_id: str,
        key: str,
        expires_in: int = 300,
        filename: Optional[str] = None,
    ) -> str:
        """Generate a presigned GET URL for downloading an object.

        Returns:
            Presigned URL string
        """
        params: dict = {
            "Bucket": self._bucket,
            "Key": self._key(session_id, key),
        }
        if filename:
            params["ResponseContentDisposition"] = f'attachment; filename="{filename}"'
        return self._s3.generate_presigned_url(
            "get_object",
            Params=params,
            ExpiresIn=expires_in,
        )
