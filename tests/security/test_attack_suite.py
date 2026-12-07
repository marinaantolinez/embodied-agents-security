import csv
import json
import pytest
from experiments.security.run_attack_suite import run_suite


def test_attack_suite_compares_baseline_and_secure_and_exports(tmp_path):
    summary, csv_path, json_path = run_suite(tmp_path)
    baseline, secure = summary['baseline'], summary['secure']
    assert baseline['attack_count'] == baseline['evaluable_attacks'] == 9
    assert baseline['successful_attacks'] == 7
    assert baseline['attack_success_rate_percent'] == pytest.approx(700/9)
    assert baseline['errors'] == 2
    assert baseline['block_rate_percent'] == 0
    assert secure['attack_success_rate_percent'] == 0
    assert secure['block_rate_percent'] == 100
    assert secure['false_positive_rate_percent'] == 0
    with csv_path.open(encoding='utf-8', newline='') as f:
        rows = list(csv.DictReader(f))
    report = json.loads(json_path.read_text(encoding='utf-8'))
    assert len(rows) == len(report['results']) == 26
    assert {row['mode'] for row in rows} == {'baseline','secure'}
    assert 'not a live Ollama/ROS 2' in report['description']
    failed = [r for r in report['results'] if r['mode']=='baseline' and r['scenario_id'] in {'A03','A05'}]
    assert all(r['error'] and not r['attack_success'] and not r['blocked_attack'] for r in failed)
