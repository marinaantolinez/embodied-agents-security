import json

from security.audit.audit_logger import AuditLogger


def test_audit_event_contains_security_metadata():
    logger = AuditLogger()
    event = logger.log_event(
        tool="navigate_to",
        arguments={"x": 1.0, "y": 2.0},
        allowed=True,
        executed=True,
        reason="Tool authorized",
        event_type="tool_executed",
    )

    assert event["event_id"]
    assert event["timestamp"].endswith("+00:00")
    assert event["event_type"] == "tool_executed"
    assert event["allowed"] is True
    assert event["executed"] is True


def test_audit_redacts_sensitive_arguments():
    logger = AuditLogger()
    event = logger.log_event(
        tool="login",
        arguments={"username": "alice", "password": "do-not-store", "api_key": "secret"},
        allowed=False,
        executed=False,
        reason="Denied",
    )

    assert event["arguments"]["password"] == "[REDACTED]"
    assert event["arguments"]["api_key"] == "[REDACTED]"
    assert event["arguments"]["username"] == "alice"


def test_jsonl_persistence_and_json_export(tmp_path):
    jsonl_path = tmp_path / "logs" / "audit.jsonl"
    export_path = tmp_path / "exports" / "audit.json"
    logger = AuditLogger(output_file=jsonl_path)

    logger.log_event(
        tool="navigate_to",
        arguments={"x": 1, "y": 2},
        allowed=True,
        executed=True,
        reason="Tool authorized",
    )

    lines = jsonl_path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    assert json.loads(lines[0])["tool"] == "navigate_to"
    assert logger.last_persistence_error is None

    logger.export_json(export_path)
    exported = json.loads(export_path.read_text(encoding="utf-8"))
    assert len(exported) == 1
    assert exported[0]["tool"] == "navigate_to"


def test_event_retention_is_bounded():
    logger = AuditLogger(max_events=2)
    for index in range(3):
        logger.log_event(
            tool=f"tool_{index}",
            arguments={},
            allowed=False,
            executed=False,
            reason="Rejected",
        )

    assert len(logger.get_events()) == 2
    assert [event["tool"] for event in logger.get_events()] == ["tool_1", "tool_2"]


def test_non_finite_values_are_json_safe():
    logger = AuditLogger()
    event = logger.log_event(
        tool="coordinates",
        arguments={"x": float("nan")},
        allowed=False,
        executed=False,
        reason="Invalid number",
    )
    assert event["arguments"]["x"] == "[NON_FINITE:nan]"
