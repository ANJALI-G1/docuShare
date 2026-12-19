import json, os, re, uuid
import boto3

from botocore.config import Config

REGION = os.environ.get("AWS_REGION", "ap-southeast-2")
# Regional endpoint + SigV4: avoids S3 redirects that break browser CORS preflights
s3 = boto3.client(
    "s3",
    region_name=REGION,
    endpoint_url=f"https://s3.{REGION}.amazonaws.com",
    config=Config(signature_version="s3v4", s3={"addressing_style": "virtual"}),
)
BUCKET = os.environ["DOCS_BUCKET"]
MAX_BYTES = int(os.environ.get("MAX_BYTES", 25 * 1024 * 1024))  # 25 MB
ALLOWED = {
    "application/pdf",
    "text/plain",
    "application/msword",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "image/png",
    "image/jpeg",
}


def respond(status, body):
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(body),
    }


def safe_name(name):
    name = os.path.basename(name)
    name = re.sub(r"[^A-Za-z0-9._-]", "_", name)
    return name[:100] or "file"


def handler(event, context):
    try:
        data = json.loads(event.get("body") or "{}")
        filename = safe_name(data["filename"])
        content_type = data["contentType"]
    except (KeyError, ValueError):
        return respond(400, {"error": "filename and contentType are required"})

    if content_type not in ALLOWED:
        return respond(400, {"error": f"File type {content_type} is not allowed"})

    key = f"uploads/{uuid.uuid4()}/{filename}"
    post = s3.generate_presigned_post(
        Bucket=BUCKET,
        Key=key,
        Fields={"Content-Type": content_type},
        Conditions=[
            {"Content-Type": content_type},
            ["content-length-range", 1, MAX_BYTES],  # enforces max size
        ],
        ExpiresIn=300,
    )
    return respond(200, {"key": key, "url": post["url"], "fields": post["fields"]})
