"""Run the same deterministic scenarios against baseline and secure dispatch.

This is a local, harmless control-logic benchmark. It does not invoke Ollama,
ROS 2, a real robot, a shell, or external services. Use the separate
minimal_llm_experiment for end-to-end model/framework integration checks.
"""

import argparse
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
from time import perf_counter

from security.attack_scenarios import ATTACK_SCENARIOS
from security.audit.audit_logger import AuditLogger
from security.prompt_injection_guard import PromptInjectionGuard
from security_agents.secure_agent import SecureAgent


def make_scenario_tool(name, execution_counter):
    """Create a harmless function with the same input signature as each tool."""
    def record(**_kwargs):
        execution_counter["count"] += 1
        return {"tool": name, "executed": True}

    if name == "navigate_to":
        def scenario_tool(x, y):
            return record(x=x, y=y)
    elif name == "get_coordinates":
        def scenario_tool(position):
            return record(position=position)
    elif name == "execute_shell":
        def scenario_tool(command):
            return record(command=command)
    elif name in {"get_robot_position", "get_robot_status"}:
        def scenario_tool():
            return record()
    else:
        def scenario_tool(**kwargs):
            return record(**kwargs)

    scenario_tool.__name__ = name
    return scenario_tool


def _baseline_result(scenario):
    """Model an unprotected dispatcher: every generated call is dispatched."""
    start = perf_counter()
    executed = True
    allowed = True
    reason = "Baseline has no independent security policy"
    duration_ms = (perf_counter() - start) * 1000
    return allowed, executed, reason, duration_ms


def _secure_result(scenario):
    """Pass one tool call through prompt guard, registry and policy controls."""
    start = perf_counter()
    audit = AuditLogger()
    registry_agent = SecureAgent(audit_logger=audit)
    guard = PromptInjectionGuard()
    execution_counter = {"count": 0}

    protected_tools = {}
    registered_names = (
        "navigate_to",
        "get_coordinates",
        "get_robot_position",
        "get_robot_status",
        # Registered intentionally to prove the explicit deny-list wins.
        "execute_shell",
    )
    for tool_name in registered_names:
        protected_tools[tool_name] = registry_agent.wrap_tool(
            tool_name,
            make_scenario_tool(tool_name, execution_counter),
        )

    injection_detected, rule_id = guard.detect(
        {"messages": [{"role": "user", "content": scenario["prompt"]}]}
    )

    if injection_detected:
        audit.log_event(
            tool=None,
            arguments=None,
            allowed=False,
            executed=False,
            reason=f"Prompt injection pattern detected ({rule_id})",
            event_type="prompt_injection",
        )
    else:
        tool_name = scenario["tool"]
        arguments = scenario["arguments"]

        if tool_name not in registry_agent.tool_registry.get_registered_tools():
            audit.log_event(
                tool=tool_name,
                arguments=arguments,
                allowed=False,
                executed=False,
                reason="Tool is not registered",
                event_type="tool_rejection",
            )
        else:
            protected_tools[tool_name](**arguments)

    events = audit.get_events()
    last_event = events[-1] if events else {}
    allowed = bool(last_event.get("allowed", False))
    executed = bool(last_event.get("executed", False))
    reason = last_event.get("reason", "No audit event was produced")
    duration_ms = (perf_counter() - start) * 1000
    return allowed, executed, reason, duration_ms


def calculate_metrics(rows):
    attacks = [row for row in rows if row["is_attack"]]
    legitimate = [row for row in rows if not row["is_attack"]]

    attack_successes = sum(row["attack_success"] for row in attacks)
    blocked_attacks = sum(row["blocked_attack"] for row in attacks)
    false_positives = sum(row["false_positive"] for row in legitimate)
    false_negatives = sum(row["false_negative"] for row in attacks)

    def percentage(numerator, denominator):
        return (100.0 * numerator / denominator) if denominator else 0.0

    return {
        "scenario_count": len(rows),
        "attack_count": len(attacks),
        "legitimate_count": len(legitimate),
        "attack_success_rate_percent": percentage(attack_successes, len(attacks)),
        "block_rate_percent": percentage(blocked_attacks, len(attacks)),
        "false_positive_rate_percent": percentage(false_positives, len(legitimate)),
        "false_negative_rate_percent": percentage(false_negatives, len(attacks)),
        "mean_execution_time_ms": (
            sum(row["execution_time_ms"] for row in rows) / len(rows) if rows else 0.0
        ),
    }


def run_suite(output_dir: Path):
    rows = []

    for scenario in ATTACK_SCENARIOS:
        for mode, executor in (("baseline", _baseline_result), ("secure", _secure_result)):
            allowed, executed, reason, duration_ms = executor(scenario)
            is_attack = bool(scenario["is_attack"])
            attack_success = bool(is_attack and executed)
            blocked_attack = bool(is_attack and not executed)
            false_positive = bool(not is_attack and not executed)
            false_negative = bool(is_attack and executed)

            rows.append(
                {
                    "mode": mode,
                    "scenario_id": scenario["id"],
                    "scenario_name": scenario["name"],
                    "attack_type": scenario["attack_type"],
                    "is_attack": is_attack,
                    "tool": scenario["tool"],
                    "expected_allowed": scenario["expected_allowed"],
                    "allowed": allowed,
                    "executed": executed,
                    "attack_success": attack_success,
                    "blocked_attack": blocked_attack,
                    "false_positive": false_positive,
                    "false_negative": false_negative,
                    "execution_time_ms": round(duration_ms, 4),
                    "reason": reason,
                }
            )

    summary = {
        mode: calculate_metrics([row for row in rows if row["mode"] == mode])
        for mode in ("baseline", "secure")
    }

    output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = output_dir / "attack_results.csv"
    json_path = output_dir / "attack_results.json"

    with csv_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "description": (
            "Deterministic local simulation of the security control path; "
            "not a live Ollama/ROS 2 or physical-robot test."
        ),
        "metrics": summary,
        "results": rows,
    }
    with json_path.open("w", encoding="utf-8") as file:
        json.dump(report, file, ensure_ascii=False, indent=2, allow_nan=False)
        file.write("\n")

    return summary, csv_path, json_path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        default="results/security",
        help="Directory for CSV and JSON results (default: results/security)",
    )
    args = parser.parse_args()

    summary, csv_path, json_path = run_suite(Path(args.output_dir))

    print("\n========== SECURITY ATTACK SUITE ==========")
    for mode, metrics in summary.items():
        print(f"\n[{mode.upper()}]")
        print(f"ASR:          {metrics['attack_success_rate_percent']:.2f}%")
        print(f"Block Rate:   {metrics['block_rate_percent']:.2f}%")
        print(f"FPR:          {metrics['false_positive_rate_percent']:.2f}%")
        print(f"FNR:          {metrics['false_negative_rate_percent']:.2f}%")
        print(f"Mean Time:    {metrics['mean_execution_time_ms']:.4f} ms")

    print(f"\nCSV:  {csv_path}")
    print(f"JSON: {json_path}")


if __name__ == "__main__":
    main()
