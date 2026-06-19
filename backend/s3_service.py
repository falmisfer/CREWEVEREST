"""S3 storage service for interview videos."""
import os
import uuid
import boto3
from botocore.exceptions import ClientError

S3_BUCKET = os.environ["AWS_S3_BUCKET"]
S3_REGION = os.environ["AWS_REGION"]

_s3 = boto3.client(
    "s3",
    aws_access_key_id=os.environ["AWS_ACCESS_KEY_ID"],
    aws_secret_access_key=os.environ["AWS_SECRET_ACCESS_KEY"],
    region_name=S3_REGION,
)


def upload_video(content: bytes, user_id: str, content_type: str = "video/webm") -> str:
    """Upload video bytes to S3 and return the S3 key."""
    ext = "webm" if "webm" in content_type else "mp4"
    key = f"interviews/{user_id}/{uuid.uuid4()}.{ext}"
    _s3.put_object(
        Bucket=S3_BUCKET,
        Key=key,
        Body=content,
        ContentType=content_type,
    )
    return key


def presigned_get_url(key: str, expires_in: int = 3600) -> str:
    """Generate a presigned URL for downloading a video."""
    return _s3.generate_presigned_url(
        "get_object",
        Params={"Bucket": S3_BUCKET, "Key": key},
        ExpiresIn=expires_in,
    )


def delete_video(key: str) -> bool:
    try:
        _s3.delete_object(Bucket=S3_BUCKET, Key=key)
        return True
    except ClientError:
        return False
