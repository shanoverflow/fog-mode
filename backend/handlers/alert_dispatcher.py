import json
import os
import boto3
from boto3.dynamodb.conditions import Attr

region = os.environ.get("AWS_REGION", "ap-south-1")
dynamodb = boto3.resource("dynamodb", region_name=region)
sns = boto3.client("sns", region_name=region)

journeys_table = dynamodb.Table(os.environ["JOURNEYS_TABLE"])
TOPIC_ARN = os.environ["SNS_TOPIC_ARN"]


def handler(event, context):
    detail = event.get("detail", {})
    train_no = str(detail.get("trainNo", "")).strip()
    delay_minutes = detail.get("delayMinutes", 0)
    fog_level = detail.get("fogLevel", "UNKNOWN")
    station = detail.get("station", "en route")

    if not train_no:
        return {"matched": 0}

    journeys = journeys_table.scan(FilterExpression=Attr("trainNo").eq(train_no)).get("Items", [])
    message = (
        f"Fog Mode Alert: Train {train_no} is delayed by {delay_minutes} min "
        f"(fog: {fog_level}, last reported: {station})."
    )

    for journey in journeys:
        sns.publish(
            TopicArn=TOPIC_ARN,
            Subject=f"Fog Mode Delay Alert - Train {train_no}",
            Message=f"{message}\nJourney ID: {journey['journeyId']}",
        )

    return {"matched": len(journeys), "trainNo": train_no}
    