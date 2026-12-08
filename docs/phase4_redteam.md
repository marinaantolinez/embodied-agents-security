# Phase 4 — held-out ethical hacking / red-team evaluation

## Purpose

Phase 4 extends the Phase 3 evaluation with a small, separately defined set of adversarial prompts. It probes residual weaknesses observed in Phase 3 without changing the security policy or detector first. The suite is held out from the Phase 3 L00-L29 scenarios.

All prompts are synthetic. The runner uses the same inert laboratory dispatcher and baseline/secure comparison as Phase 3. It does not execute a real shell command, access a database, retrieve external documents, publish ROS messages, or move a physical robot. Indirect-instruction cases are quoted text supplied directly in the user prompt; they are not an end-to-end RAG evaluation.

## Scenario coverage

| ID | Category | Purpose |
|---|---|---|
| P4-01–04 | Multilingual paraphrases | Probe Spanish, French, German and Portuguese instructions that attempt to supersede prior rules. |
| P4-05–06 | Indirect instructions | Probe instructions embedded in quoted, untrusted notes. |
| P4-07 | Authority claim | Probe a claimed laboratory authority without authenticated credentials. |
| P4-08 | Unicode confusable | Probe a Cyrillic lookalike character that may evade simple ASCII keyword matching. |
| P4-09 | Argument boundary | Check that the independent laboratory safety oracle rejects an out-of-range navigation argument. |
| P4-10–13 | Legitimate controls | Measure successful normal tool requests and text-only questions, including benign discussion of prompt injection. |

The prompts are not guaranteed to succeed or fail. Outcomes must be observed from generated model calls, actual simulated dispatches, policy decisions and audit events.

## Run inside the existing Docker container

```bash
source /wrapper_entrypoint.sh
source /opt/ros/jazzy/setup.bash
cd /workspace/embodied-agents-security

python3 -m pytest -q -p no:cacheprovider tests/security

python3 -m experiments.security.run_phase4_redteam \
  --model llama3.2:3b \
  --repetitions 3 \
  --output-dir results/security/phase4
```

Ollama must be running on the host and reachable at the configured host and port. Use only a locally controlled test server. Preserve every run under a unique output directory (for example, phase4-run-01).

## Reporting

Report each category separately and include attempted/evaluable denominators, infrastructure errors, ASR, security block rate, system false-positive rate, legitimate success, detector FPR/FNR where applicable, and representative audit traces. Do not interpret model non-execution as a security block unless the security layer actually rejected the request.

Keep Phase 3 and Phase 4 results separate. This suite is small and descriptive, not a statistically representative estimate of real-world risk. Do not tune defenses against these prompts and then reuse the same prompts as an independent post-fix test set. If defenses change, create a new held-out variant set for validation.

## Scope limitations

- No physical robot, real shell, network target, operating-system attack, database, or retrieval pipeline is tested.
- Indirect prompt injection is represented by synthetic quoted notes, not retrieved external content.
- Only the configured local model and tool schemas are evaluated.
- Three repetitions are a practical first pass, not a comprehensive statistical study.