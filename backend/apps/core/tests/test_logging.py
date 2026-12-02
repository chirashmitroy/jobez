import json
import logging

from apps.core.logging import JsonFormatter
from apps.core.request_context import current_request_id


def test_json_formatter_includes_request_id_and_extra_fields():
    token = current_request_id.set("req-12345678")
    try:
        record = logging.makeLogRecord({"msg": "request", "levelname": "INFO", "name": "fmc", "status": 200})
        line = json.loads(JsonFormatter().format(record))
    finally:
        current_request_id.reset(token)

    assert line["message"] == "request"
    assert line["request_id"] == "req-12345678"
    assert line["status"] == 200
