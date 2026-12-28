import json


def lambda_handler(event, context):
    return {
        "statusCode": 200,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps({
            "version": "2.0.0",
            "environment": "green",
            "message": "Hello from version 2",
            "request_id": context.aws_request_id,
        }),
    }
