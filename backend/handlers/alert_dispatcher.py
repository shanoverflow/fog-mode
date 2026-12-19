import json
import os
import time
from typing import Optional
import urllib.error
import urllib.request
import boto3
from boto3.dynamodb.conditions import Attr
from botocore.exceptions import ClientError

region = os.environ.get("AWS_REGION", "ap-south-1")
dynamodb = boto3.resource("dynamodb", region_name=region)
sns = boto3.client("sns", region_name=region)

journeys_table = dynamodb.Table(os.environ["JOURNEYS_TABLE"])
DEDUP_TABLE = os.environ.get("DEDUP_TABLE", "FogMode_AlertDedup")
dedup_table = dynamodb.Table(DEDUP_TABLE)
TOPIC_ARN = os.environ["SNS_TOPIC_ARN"]

MIN_DELAY_MINUTES = int(os.environ.get("MIN_DELAY_MINUTES", "30"))
COOLDOWN_MINUTES = int(os.environ.get("COOLDOWN_MINUTES", "30"))
ALERT_FOG_LEVELS = {
    x.strip().upper()
    for x in os.environ.get("ALERT_FOG_LEVELS", "DENSE,VERY_DENSE").split(",")
    if x.strip()
}

STATION_CONTEXT = {
    "KJM": {"visibility_m": 120, "hint": "Outer signal congestion likely; allow 20 min buffer at KR Puram."},
    "SBC": {"visibility_m": 250, "hint": "Check Platform 1-4 display boards for rescheduled departure."},
    "NDLS": {"visibility_m": 50, "hint": "Severe northern fog belt; expect slow speed restrictions near Ghaziabad."},
    "BZA": {"visibility_m": 180, "hint": "Connecting trains on Vijayawada route may hold briefly."},
}

STATION_COORDS = {
    "KJM": (13.0012, 77.7056),
    "SBC": (12.9784, 77.5698),
    "NDLS": (28.6419, 77.2195),
    "BZA": (16.5186, 80.6199),
}


def fetch_live_visibility_m(station: str) -> Optional[int]:
    coords = STATION_COORDS.get(station)
    if not coords:
        return None
    lat, lon = coords
    url = (
        f"https://api.open-meteo.com/v1/forecast"
        f"?latitude={lat}&longitude={lon}&hourly=visibility&forecast_days=1"
    )
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "FogMode/1.0"})
        with urllib.request.urlopen(req, timeout=2.5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        values = data.get("hourly", {}).get("visibility") or []
        for v in values:
            if isinstance(v, (int, float)) and v >= 0:
                return int(round(v))
    except (urllib.error.URLError, TimeoutError, ValueError, KeyError):
        return None
    return None


def should_trigger_alert(delay_minutes: int, fog_level: str) -> bool:
    return delay_minutes >= MIN_DELAY_MINUTES or fog_level.upper() in ALERT_FOG_LEVELS


def claim_cooldown(alert_key: str) -> bool:
    now = int(time.time())
    ttl = now + (COOLDOWN_MINUTES * 60)
    try:
        dedup_table.put_item(
            Item={"alertKey": alert_key, "createdAt": now, "ttl": ttl},
            ConditionExpression="attribute_not_exists(alertKey)",
        )
        return True
    except ClientError as exc:
        if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
            return False
        raise


def handler(event, context):
    detail = event.get("detail", {})
    train_no = str(detail.get("trainNo", "")).strip()
    delay_minutes = int(detail.get("delayMinutes", 0))
    fog_level = str(detail.get("fogLevel", "UNKNOWN")).strip().upper()
    station = str(detail.get("station", "en route")).strip().upper()

    if not train_no:
        return {"matched": 0, "sent": 0, "suppressed": 0}

    if not should_trigger_alert(delay_minutes, fog_level):
        return {
            "matched": 0,
            "sent": 0,
            "suppressed": 0,
            "skipped": "below_threshold",
            "trainNo": train_no,
        }

    journeys = journeys_table.scan(FilterExpression=Attr("trainNo").eq(train_no)).get("Items", [])
    fallback = STATION_CONTEXT.get(
        station,
        {"visibility_m": 200, "hint": "Monitor live station announcements."},
    )
    live_vis = fetch_live_visibility_m(station)
    visibility_m = live_vis if live_vis is not None else fallback["visibility_m"]
    source_label = "Open-Meteo live" if live_vis is not None else "fallback estimate"

    sent = 0
    suppressed = 0

    for journey in journeys:
        if journey.get("optOut") is True:
            suppressed += 1
            continue

        journey_id = str(journey.get("journeyId", "unknown"))
        alert_key = f"{journey_id}#{station}#{fog_level}"
        if not claim_cooldown(alert_key):
            suppressed += 1
            continue

        message = (
            f"Fog Mode Alert: Train {train_no} is delayed by {delay_minutes} min "
            f"(fog: {fog_level}, last reported: {station}, visibility: ~{visibility_m}m [{source_label}]).\n"
            f"Travel Hint: {fallback['hint']}\n"
            f"Journey ID: {journey_id}"
        )
        sns.publish(
            TopicArn=TOPIC_ARN,
            Subject=f"Fog Mode Delay Alert - Train {train_no}",
            Message=message,
        )
        sent += 1

    return {
        "matched": len(journeys),
        "sent": sent,
        "suppressed": suppressed,
        "trainNo": train_no,
    }