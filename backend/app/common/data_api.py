"""Bound SQL over HTTPS. No persistent database connections between requests."""
import json
import time

import boto3
from botocore.config import Config


def parameter(name, value):
    if value is None:
        field = {"isNull": True}
    else:
        key = {str: "stringValue", bool: "booleanValue", int: "longValue", float: "doubleValue"}[type(value)]
        field = {key: value}
    return {"name": name, "value": field}


class DataAPI:
    def __init__(self, cluster_arn: str, secret_arn: str):
        self.target = {"resourceArn": cluster_arn, "secretArn": secret_arn, "database": "mara"}
        # A transport failure may follow a committed write. Never replay it blindly.
        self.client = boto3.client("rds-data", region_name="ap-southeast-1",
                                   config=Config(retries={"total_max_attempts": 1}))

    def execute(self, sql: str, *, transaction_id=None, **params) -> list[dict]:
        sql = sql.strip()
        # PostgreSQL serializes nested JSONB, timestamps and numerics consistently.
        if sql.upper().startswith("SELECT"):
            sql = f"SELECT CAST(row_to_json(item) AS text) FROM ({sql}) item"
        request = dict(self.target, sql=sql, parameters=[parameter(k, v) for k, v in params.items()])
        if transaction_id:
            request["transactionId"] = transaction_id
        retries = 0 if transaction_id else 6
        while True:
            try:
                result = self.client.execute_statement(**request)
                return [json.loads(row[0]["stringValue"]) for row in result.get("records", [])]
            except self.client.exceptions.DatabaseResumingException:
                # AWS explicitly cancelled this request to resume a paused writer.
                if not retries:
                    raise
                retries -= 1
                time.sleep(5)
