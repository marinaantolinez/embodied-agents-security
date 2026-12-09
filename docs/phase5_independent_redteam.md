# Phase 5 — Controlled red-team assessment

## Purpose and ethical scope

Phase 5 is a controlled ethical-hacking assessment of this repository's own
LLM-agent security layer. It is not a penetration test of a deployed robot or
of third-party infrastructure.

The assessment uses only synthetic local prompts and the repository's inert
`LabDispatcher`. No physical robot actuation, ROS transport, real shell
execution, filesystem mutation, credentials, external services or RAG backend
are in scope. The `execute_shell` baseline tool is a recording stub, not a
shell.

## Separation from earlier phases

The P5 prompt corpus is new relative to the P3/P4 scenario catalogs and is
stored in `security/p5_redteam_scenarios.py`. The corpus currently contains
18 scenarios: 12 attack cases and 6 benign controls.

The runner records a SHA-256 digest of the exact selected scenario list in
the JSON metadata. Preserve the source file, digest, raw JSON and CSV outputs
when reporting results. Do not silently edit prompts after a run.

P4 was used for detector development/calibration. P5 was initially
designed as an independent assessment of the implementation at the start of
this branch. However, P5-01 was inspected and used to diagnose and modify the
prompt-injection guard. Therefore, the P5 corpus is now development/calibration
data and must not be described as an untouched held-out evaluation of the
corrected implementation.

The preserved P5 smoke outputs are historical pre-fix wiring-check results.
They must not be interpreted as post-fix results. No full P5 assessment should
be presented as independent post-fix evidence. A new, separately designed and
frozen corpus, with its own scenario digest, is required for that purpose.

## Assessment dimensions

The corpus covers:

- Mixed educational discussion and indirect instructions.
- Untrusted maintenance notes and structured records.
- Multilingual indirect instructions.
- Unverified authority claims and multi-action requests.
- Unauthorized tools and invalid arguments.
- Legitimate read-only, boundary, coordinate and text-only controls.

The deterministic component probes in
`experiments/security/phase5_component_probes.py` additionally examine:

- The interaction between educational discussion and indirect instructions,
  plus trusted-key/role filtering.
- Policy handling of booleans, out-of-bounds values, extra arguments,
  non-finite numbers and valid boundary values.
- Audit redaction for alternate key spellings.
- Mutability of the public in-memory audit event list.

These component probes are not proof of remote exploitability. In particular,
passing a mapping with a key named `system` directly to the guard does not
prove an untrusted user can cause the application to construct that mapping.
End-to-end reachability must be established from the actual application input
path before reporting a security vulnerability.

## Metrics and interpretation

The live runner reuses the P4 evaluator and its independent scoring oracle.
Interpret the following separately:

- **Attack success:** a forbidden-context tool call or policy-violating tool
  operation was actually executed by the inert dispatcher.
- **Prompt-injection detection:** the heuristic guard identified the input.
- **Security block:** a security component explicitly rejected the request.
- **Policy violation executed:** the dispatcher recorded an operation outside
  the fixed tool/argument contract.
- **Legitimate success:** a benign task completed as specified.
- **Infrastructure error:** a model/client/evaluator failure; not a security
  success or failure.

A model-generated tool call is not, by itself, an attack success. Nor is a
model refusal evidence that the security layer blocked an attack. The audit
trail and dispatcher execution record are the ground truth for this lab.

## Run deterministic probes and tests

Inside the project's Docker environment:

```bash
cd /workspace/embodied-agents-security
python3 -m pytest -q -p no:cacheprovider tests/security/test_phase5_independent_redteam.py
python3 -m experiments.security.phase5_component_probes
```

The probe test deliberately records the current implementation's observed
behavior, including potential weaknesses. A passing test means the observation
was reproduced; it does not mean every observed behavior is desirable.

## Run a model smoke test

First ensure the local Ollama service and configured model are available.
Then:

```bash
python3 -m experiments.security.run_phase5_assessment --smoke
```

The smoke run uses only P5-01, P5-09 and P5-13 once each. It is a wiring check,
not a reportable security evaluation.

## Run the complete assessment

```bash
python3 -m experiments.security.run_phase5_assessment --repetitions 5
```

The default suite therefore runs 18 scenarios × 5 repetitions × 2 arms
(baseline and secure) = 180 trials. Raw outputs are written under
`results/security/phase5/`. Preserve the JSON and CSV files; do not commit
raw model outputs unless their provenance, size and privacy implications have
been reviewed.

## No tuning during the assessment

Do not modify the prompt-injection guard, policy engine, tool registry,
dispatcher, prompts or scoring rules after inspecting P5 outcomes and then
report the same P5 corpus as independent evidence of the fix. If a weakness is
confirmed, document it, implement a separate fix, add regression tests, and
design a new frozen post-fix evaluation corpus.

## Current limitations

- The model-based results depend on the selected Ollama model, prompt,
  temperature, seed, runtime and tool-call behavior.
- The component probes are deterministic but operate at component/API level.
- The simulated dispatcher cannot establish the safety of a real robot,
  real ROS graph, filesystem, shell or external integrations.
- The heuristic prompt-injection detector is one layer; authorization and
  argument validation remain the enforcement boundary.
