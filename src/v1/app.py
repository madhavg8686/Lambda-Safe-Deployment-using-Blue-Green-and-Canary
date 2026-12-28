import json


def lambda_handler(event, context):
    return {
        "statusCode": 200,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps({
            "version": "1.0.0",
            "environment": "blue",
            "message": "Hello from version 1",
            "request_id": context.aws_request_id,
        }),
    }
