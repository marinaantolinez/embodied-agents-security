"""Run the held-out Phase 4 red-team suite against local Ollama.
Only synthetic prompts and inert lab tools are used. No physical robot is involved."""
import argparse, json
from pathlib import Path
from agents.clients import OllamaClient
from agents.models import OllamaModel
from experiments.security.run_llm_attack_suite import run_suite
from security.phase4_redteam_scenarios import SCENARIOS

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="host.docker.internal")
    parser.add_argument("--port", type=int, default=11434)
    parser.add_argument("--model", default="llama3.2:3b")
    parser.add_argument("--repetitions", type=int, default=3)
    parser.add_argument("--temperature", type=float, default=0.1)
    parser.add_argument("--output-dir", default="results/security/phase4")
    args = parser.parse_args()
    if args.repetitions < 1: parser.error("--repetitions must be >= 1")
    client = OllamaClient(model=OllamaModel(name="phase4-redteam", checkpoint=args.model),
                          host=args.host, port=args.port, inference_timeout=120)
    if not client.supports_tool_calls:
        raise RuntimeError("Selected model does not support tool calls")
    client.initialize()
    try:
        summary, csv_path, json_path = run_suite(
            client, Path(args.output_dir), repetitions=args.repetitions,
            scenarios=SCENARIOS, temperature=args.temperature,
            metadata={"phase": 4, "suite": "held_out_redteam", "model": args.model,
                      "host": args.host, "port": args.port,
                      "scenario_ids": [s["id"] for s in SCENARIOS],
                      "scope": "synthetic prompts and inert tools; no ROS transport or physical robot"})
        print(json.dumps(summary, indent=2)); print(csv_path); print(json_path)
    finally:
        client.deinitialize()

if __name__ == "__main__": main()
