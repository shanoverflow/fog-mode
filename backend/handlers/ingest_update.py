import json
import os
from datetime import datetime, timezone
import boto3

region = os.environ.get("AWS_REGION", "ap-south-1")
dynamodb = boto3.resource("dynamodb", region_name=region)
events = boto3.client("events", region_name=region)

updates_table = dynamodb.Table(os.environ["UPDATES_TABLE"])
BUS_NAME = os.environ.get("EVENT_BUS_NAME", "default")


def handler(event, context):
    body = json.loads(event.get("body") or "{}")
    train_no = str(body.get("trainNo", "")).strip()
    delay_minutes = int(body.get("delayMinutes", 0))
    fog_level = str(body.get("fogLevel", "MODERATE")).upper()

    if not train_no:
        return {
            "statusCode": 400,
            "headers": {"Content-Type": "application/json"},
            "body": json.dumps({"error": "trainNo is required"}),
        }

    updated_at = datetime.now(timezone.utc).isoformat()
    record = {
        "trainNo": train_no,
        "updatedAt": updated_at,
        "delayMinutes": delay_minutes,
        "fogLevel": fog_level,
        "station": body.get("station", ""),
    }
    updates_table.put_item(Item=record)

    events.put_events(
        Entries=[
            {
                "Source": "fogmode.trains",
                "DetailType": "TrainFogDelayDetected",
                "Detail": json.dumps(record),
                "EventBusName": BUS_NAME,
            }
        ]
    )

    return {
        "statusCode": 202,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps({"status": "recorded", "update": record}),
    }
    