import json, os, secrets, time
from datetime import datetime, timedelta, timezone

import boto3
from botocore.exceptions import ClientError

from botocore.config import Config

REGION = os.environ.get("AWS_REGION", "ap-southeast-2")
# Regional endpoint + SigV4: avoids S3 redirects that break browser CORS preflights
s3 = boto3.client(
    "s3",
    region_name=REGION,
    endpoint_url=f"https://s3.{REGION}.amazonaws.com",
    config=Config(signature_version="s3v4", s3={"addressing_style": "virtual"}),
)
ssm = boto3.client("ssm")
table = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])

BUCKET = os.environ["DOCS_BUCKET"]
MODE = os.environ.get("MODE", "s3")  # "s3" or "cloudfront"
CF_DOMAIN = os.environ.get("CF_DOMAIN", "")
CF_KEY_PAIR_ID = os.environ.get("CF_KEY_PAIR_ID", "")
CF_PRIVATE_KEY_PARAM = os.environ.get("CF_PRIVATE_KEY_PARAM", "")

ALLOWED_EXPIRY = {900, 3600, 21600, 86400, 604800}
HANDOFF_SECONDS = 10  # the real signed URL lives only this long
_private_key = None


def respond(status, body):
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(body, default=int),
    }


def gone_page():
    html = ("<!doctype html><meta charset=utf-8><title>Link unavailable</title>"
            "<body style='font-family:Georgia,serif;max-width:32rem;margin:15vh auto;padding:0 1rem'>"
            "<h1>This link is no longer available</h1>"
            "<p>It has expired or the sender revoked it. Ask them for a new one.</p>")
    return {"statusCode": 410, "headers": {"Content-Type": "text/html"}, "body": html}


def sign(key, seconds):
    if MODE == "cloudfront":
        import rsa  # bundle with the function: pip install rsa -t package/
        from botocore.signers import CloudFrontSigner

        global _private_key
        if _private_key is None:
            _private_key = ssm.get_parameter(
                Name=CF_PRIVATE_KEY_PARAM, WithDecryption=True
            )["Parameter"]["Value"]
        priv = rsa.PrivateKey.load_pkcs1(_private_key.encode())
        signer = CloudFrontSigner(CF_KEY_PAIR_ID, lambda m: rsa.sign(m, priv, "SHA-1"))
        expires = datetime.now(timezone.utc) + timedelta(seconds=seconds)
        return signer.generate_presigned_url(f"https://{CF_DOMAIN}/{key}", date_less_than=expires)
    return s3.generate_presigned_url(
        "get_object", Params={"Bucket": BUCKET, "Key": key}, ExpiresIn=seconds
    )


def create_link(event):
    try:
        data = json.loads(event.get("body") or "{}")
        key, expires_in = data["key"], int(data["expiresIn"])
    except (KeyError, ValueError):
        return respond(400, {"error": "key and expiresIn are required"})
    if not key.startswith("uploads/") or ".." in key:
        return respond(400, {"error": "Invalid key"})
    if expires_in not in ALLOWED_EXPIRY:
        return respond(400, {"error": "Invalid expiry"})
    try:
        s3.head_object(Bucket=BUCKET, Key=key)
    except ClientError:
        return respond(404, {"error": "File not found"})

    now = int(time.time())
    item = {
        "id": secrets.token_urlsafe(8),
        "key": key,
        "filename": key.rsplit("/", 1)[-1],
        "createdAt": now,
        "expiresAt": now + expires_in,
        "revoked": False,
        "ttl": now + expires_in + 86400,  # DynamoDB removes the record a day after expiry
    }
    table.put_item(Item=item)
    return respond(200, with_url(item, event))


def with_url(item, event):
    domain = event["requestContext"]["domainName"]
    return {**item, "url": f"https://{domain}/d/{item['id']}"}


def list_links(event):
    items, start = [], None
    while True:
        kwargs = {"ExclusiveStartKey": start} if start else {}
        page = table.scan(**kwargs)
        items += page["Items"]
        start = page.get("LastEvaluatedKey")
        if not start:
            break
    items.sort(key=lambda i: i["createdAt"], reverse=True)
    return respond(200, {"links": [with_url(i, event) for i in items]})


def revoke_link(event):
    link_id = event["pathParameters"]["id"]
    try:
        table.update_item(
            Key={"id": link_id},
            UpdateExpression="SET revoked = :t",
            ConditionExpression="attribute_exists(id)",
            ExpressionAttributeValues={":t": True},
        )
    except ClientError as e:
        if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
            return respond(404, {"error": "Link not found"})
        raise
    return respond(200, {"id": link_id, "revoked": True})


def resolve_link(event):
    link_id = event["pathParameters"]["id"]
    item = table.get_item(Key={"id": link_id}, ConsistentRead=True).get("Item")
    if not item or item.get("revoked") or int(item["expiresAt"]) <= time.time():
        return gone_page()
    return {
        "statusCode": 302,
        "headers": {"Location": sign(item["key"], HANDOFF_SECONDS), "Cache-Control": "no-store"},
        "body": "",
    }


ROUTES = {
    "POST /links": create_link,
    "GET /links": list_links,
    "DELETE /links/{id}": revoke_link,
    "GET /d/{id}": resolve_link,
}


def handler(event, context):
    fn = ROUTES.get(event.get("routeKey"))
    return fn(event) if fn else respond(404, {"error": "Not found"})
