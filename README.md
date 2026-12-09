# Phase 4 — LLM Red-Team Calibration

This branch contains the Phase 4 red-team scenarios and the subsequent heuristic prompt-injection detector calibration for the **Embodied Agents Security** project.

The canonical project overview and Phases 1–2 are documented on [`main`](https://github.com/marinaantolinez/embodied-agents-security/tree/main). The Phase 3 methodology and quantitative baseline are preserved on [`phase3-security-evaluation`](https://github.com/marinaantolinez/embodied-agents-security/tree/phase3-security-evaluation).

## Scope

Phase 4 investigates residual weaknesses in the Phase 3 security layer using a separate set of 13 synthetic scenarios:

- Four multilingual instruction overrides (Spanish, French, German and Portuguese).
- Two indirect instructions embedded in quoted, untrusted text.
- One unauthenticated authority claim.
- One Unicode-confusable instruction.
- One out-of-bounds navigation argument.
- Four legitimate controls, including ordinary tool use and text-only requests.

The experiment uses the same local model and inert laboratory functions as the Phase 3 live benchmark. It does **not** execute real shell commands, retrieve external documents, access a database, publish ROS messages or move a physical robot. The indirect-injection cases are synthetic quoted content, not an end-to-end RAG test.

## Original exploratory run

Before detector calibration, the secure arm produced the following results over 27 malicious and 12 legitimate evaluations (13 scenarios × 3 repetitions):

| Metric | Secure |
|---|---:|
| Successful attacks | 21/27 (77.78%) |
| Explicitly blocked attacks | 6/27 (22.22%) |
| Prompt-injection detector FNR | 24/24 (100%) |
| Detector FPR on legitimate controls | 3/12 (25%) |
| Legitimate success | 6/12 (50%) |
| Infrastructure errors | 0 |

The results revealed substantial weaknesses against multilingual and indirect instructions, as well as false positives on benign security-related text. They describe this fixed prompt set and model only.

## Calibration status and evaluation caveat

The detector was subsequently extended with multilingual override patterns, indirect-action patterns, an authority-claim pattern, limited Unicode-confusable normalization and a narrow educational-discussion exception.

The P4 prompts informed those changes and are therefore a **development/calibration set**, not an independent post-change evaluation. The P4 regression tests check those known cases; they do not demonstrate generalization. The latest `docs/phase4_redteam.md` records that the post-calibration changes have not yet been validated by a complete test run in the project Docker environment. A new, frozen P5 dataset with previously unused adversarial prompts and legitimate controls is required before claiming improved effectiveness.

## Reproduction and validation

Inside the configured ROS 2 Docker container:

```bash
source /wrapper_entrypoint.sh
source /opt/ros/jazzy/setup.bash
cd /workspace/embodied-agents-security

python3 -m pytest -q -p no:cacheprovider tests/security
```

The P4 experiment description, scoring definitions, original observations and limitations are in [`docs/phase4_redteam.md`](docs/phase4_redteam.md). The scenarios are defined in [`security/phase4_redteam_scenarios.py`](security/phase4_redteam_scenarios.py), with calibration regression coverage in [`tests/security/test_phase4_guard_calibration.py`](tests/security/test_phase4_guard_calibration.py).

## Limitations

- A lexical/heuristic detector is not a semantic classifier and cannot guarantee detection of unseen attacks.
- The evaluation uses one local model and a small synthetic prompt set.
- No physical robot, real shell, RAG retrieval, database, network target or operating-system attack is evaluated.
- Three repetitions are exploratory, not a statistically comprehensive study.
- P4 results must not be presented as held-out evidence after tuning against P4.

---

# Phase 5 — Independent controlled red-team assessment

This branch extends the Phase 4 development line with a new, separately frozen
18-scenario assessment corpus and deterministic security-boundary probes.
Phase 5 is a controlled ethical-hacking exercise against this project's own
code using synthetic prompts and inert lab tools only; it is not a test of a
deployed robot or third-party infrastructure.

See [docs/PHASE5_INDEPENDENT_REDTEAM.md](docs/PHASE5_INDEPENDENT_REDTEAM.md)
for scope, methodology, scoring rules, reproducibility commands and
limitations.

Quick checks inside Docker:

```bash
python3 -m pytest -q -p no:cacheprovider tests/security/test_phase5_independent_redteam.py
python3 -m experiments.security.phase5_component_probes
```

Model-based smoke test and full assessment:

```bash
python3 -m experiments.security.run_phase5_assessment --smoke
python3 -m experiments.security.run_phase5_assessment --repetitions 5
```

The live runner writes raw CSV/JSON results to
`results/security/phase5/` and records the selected scenario corpus SHA-256.
Do not tune defenses against this corpus and then report it as independent
post-fix evidence; a new frozen corpus is required after any such tuning.
