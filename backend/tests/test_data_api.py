import json
import unittest
from unittest.mock import patch

from app.common.data_api import DataAPI, parameter
from botocore.exceptions import ReadTimeoutError
from botocore.stub import Stubber


class DataAPITests(unittest.TestCase):
    def setUp(self):
        with patch.dict("os.environ", AWS_ACCESS_KEY_ID="test", AWS_SECRET_ACCESS_KEY="test"):
            self.api = DataAPI("arn:aws:rds:ap-southeast-1:123456789012:cluster:mara-data",
                               "arn:aws:secretsmanager:ap-southeast-1:123456789012:secret:example")
        self.stub = Stubber(self.api.client)
        self.stub.activate()
        self.addCleanup(self.stub.deactivate)
        self.addCleanup(self.stub.assert_no_pending_responses)

    @patch("app.common.data_api.time.sleep")
    def test_resume_and_json_result(self, sleep):
        self.stub.add_client_error("execute_statement", "DatabaseResumingException")
        row = {"price": 149.5, "colors": ["green"], "attributes": {"waterproof": True}}
        self.stub.add_response("execute_statement", {"records": [[{"stringValue": json.dumps(row)}]]}, {
            **self.api.target, "sql": "SELECT CAST(row_to_json(item) AS text) FROM (SELECT :q AS name) item",
            "parameters": [{"name": "q", "value": {"stringValue": "O'Brien"}}],
        })
        self.assertEqual(self.api.execute("SELECT :q AS name", q="O'Brien"), [row])
        sleep.assert_called_once()

    def test_ambiguous_write_is_not_retried(self):
        with patch.object(self.api.client, "execute_statement",
                          side_effect=ReadTimeoutError(endpoint_url="test")) as send:
            with self.assertRaises(ReadTimeoutError):
                self.api.execute("INSERT INTO example VALUES (:flag)", flag=False)
            send.assert_called_once()
        self.assertEqual(parameter("f", False)["value"], {"booleanValue": False})
        self.assertEqual(parameter("n", None)["value"], {"isNull": True})
        self.assertEqual(parameter("i", 2)["value"], {"longValue": 2})
        self.assertEqual(parameter("t", 1.5)["value"], {"doubleValue": 1.5})
