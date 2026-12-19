import json
import os
import uuid
from datetime import datetime, timezone
import boto3

dynamodb = boto3.resource("dynamodb", region_name=os.environ.get("AWS_REGION", "ap-south-1"))
journeys_table = dynamodb.Table(os.environ["JOURNEYS_TABLE"])


def _response(status_code, payload):
    return {
        "statusCode": status_code,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(payload),
    }


def handler(event, context):
    method = (event.get("requestContext", {}).get("http", {}).get("method")
              or event.get("httpMethod")
              or "GET").upper()

    if method == "GET":
        items = journeys_table.scan().get("Items", [])
        return _response(200, {"journeys": items})

    if method == "POST":
        body = json.loads(event.get("body") or "{}")
        train_no = str(body.get("trainNo", "")).strip()
        email = str(body.get("email", "")).strip()
        if not train_no or not email:
            return _response(400, {"error": "trainNo and email are required"})

        journey = {
            "journeyId": str(uuid.uuid4()),
            "trainNo": train_no,
            "email": email,
            "origin": body.get("origin", ""),
            "destination": body.get("destination", ""),
            "createdAt": datetime.now(timezone.utc).isoformat(),
        }
        journeys_table.put_item(Item=journey)
        return _response(201, journey)

    return _response(405, {"error": "Method not allowed"})
    