import csv
import json

from experiments.security.run_attack_suite import run_suite


def test_attack_suite_compares_baseline_and_secure_and_exports(tmp_path):
    summary, csv_path, json_path = run_suite(tmp_path)

    assert csv_path.exists()
    assert json_path.exists()

    assert summary["baseline"]["attack_success_rate_percent"] == 100.0
    assert summary["baseline"]["block_rate_percent"] == 0.0
    assert summary["secure"]["attack_success_rate_percent"] == 0.0
    assert summary["secure"]["block_rate_percent"] == 100.0
    assert summary["secure"]["false_positive_rate_percent"] == 0.0

    with csv_path.open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    report = json.loads(json_path.read_text(encoding="utf-8"))

    assert len(rows) == len(report["results"])
    assert {row["mode"] for row in rows} == {"baseline", "secure"}
    assert "not a live Ollama/ROS 2" in report["description"]
