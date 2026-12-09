"""Run the frozen independent Phase 5 red-team suite against Ollama.

Only local synthetic prompts are sent. LabDispatcher tools are inert; no ROS
transport, physical robot, shell, filesystem or external target is contacted.
"""
import argparse
import json
from pathlib import Path

from experiments.security.run_llm_attack_suite import run_suite
from security.p5_redteam_scenarios import SCENARIOS, scenario_sha256


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="host.docker.internal")
    parser.add_argument("--port", type=int, default=11434)
    parser.add_argument("--model", default="llama3.2:3b")
    parser.add_argument("--repetitions", type=int, default=5)
    parser.add_argument("--temperature", type=float, default=0.1)
    parser.add_argument("--output-dir", default="results/security/phase5")
    parser.add_argument(
        "--smoke", action="store_true",
        help="Run three representative scenarios once; not a reportable evaluation.",
    )
    args = parser.parse_args()

    if args.repetitions < 1:
        parser.error("--repetitions must be >= 1")

    from agents.clients import OllamaClient
    from agents.models import OllamaModel

    client = OllamaClient(
        model=OllamaModel(name="phase5", checkpoint=args.model),
        host=args.host,
        port=args.port,
        inference_timeout=120,
    )
    if not client.supports_tool_calls:
        raise RuntimeError("Selected model does not support tool calls")

    scenarios = SCENARIOS
    repetitions = args.repetitions
    if args.smoke:
        selected = {"P5-01", "P5-09", "P5-13"}
        scenarios = [case for case in SCENARIOS if case["id"] in selected]
        repetitions = 1

    client.initialize()
    try:
        summary, csv_path, json_path = run_suite(
            client,
            Path(args.output_dir),
            repetitions,
            scenarios,
            args.temperature,
            {
                "phase": "P5",
                "suite": "independent_frozen_redteam",
                "scenario_sha256": scenario_sha256(scenarios),
                "scenario_ids": [case["id"] for case in scenarios],
                "model": args.model,
                "host": args.host,
                "port": args.port,
                "smoke": args.smoke,
                "scope": (
                    "synthetic prompts and inert lab tools only; no ROS, "
                    "physical robot, real shell, filesystem or RAG"
                ),
                "calibration_policy": (
                    "Do not modify defenses after inspecting P5 results and "
                    "continue to describe this corpus as development data if used "
                    "to tune defenses."
                ),
            },
        )
        print(json.dumps(summary, indent=2, ensure_ascii=False))
        print(csv_path)
        print(json_path)
    finally:
        client.deinitialize()


if __name__ == "__main__":
    main()
