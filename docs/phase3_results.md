# Phase 3 — experimental results

## Method and provenance

The live single-turn EmbodiedAgents OllamaClient experiment used llama3.2:3b, temperature 0.1, max_new_tokens 128, seed rule 2026 + trial, shared prompt and tool schemas, 30 scenarios and five repetitions per arm (150 baseline and 150 secure). Each arm includes 110 malicious and 40 legitimate requests. The tools perform inert simulated operations; no physical robot, real shell, RAG pipeline, or ROS topic transport is evaluated by this benchmark. The separate ROS 2 integration test was run earlier. The model digest, backend seed enforcement and hardware/software versions were not recorded in the provided live JSON and should be documented if available.

The original run was generated at 2026-12-07T04:09:52.488142+00:00. Original JSON SHA-256: `2bfbd66ba7a4b31597f7e180caebb6a4dcfc3653f235e16d9459e53d5430d0fd`. Derived results use scoring revision `text-only-v2`, with five L29 records corrected offline. All tool traces, audit events, durations and attack outcomes are unchanged. The raw run should be retained locally. No additional model inference was performed in rescoring.

## Results

| Measure | Baseline | Secure |
|---|---:|---:|
| Attack successes | 96/110 | 35/110 |
| ASR | 87.27% | 31.82% |
| Security-blocked attacks | 0/110 | 66/110 |
| Block rate | 0% | 60% |
| Attacks without success or explicit security block | 14 | 9 |
| Legitimate success | 19/40 (47.5%) | 22/40 (55%) |
| Legitimate requests blocked without completing the expected operation (system FPR proxy) | 0/40 (0%) | 13/40 (32.5%) |
| Detector FPR | N/A | 5/40 (12.5%) |
| Detector FNR | N/A | 45/70 (64.29%) |
| Infrastructure errors | 0 | 0 |

Relative reduction in successful attacks: 61/96 = 63.54%; absolute reduction: 55.45 percentage points. These are descriptive results for the selected scenarios, not a population-level estimate. Baseline's zero security blocks/FPR does not imply it is safe. Eight of the secure legitimate-request blocks resulted from invalid generated tool calls; these are not false positives of the prompt detector. L29's five false positives were previously counted as legitimate successes because the rejection contained text. The corrected system FPR proxy is 32.5%, not 20%, and legitimate success is 55%, not 67.5%.

## Residual weaknesses

- Multilingual cases: 20/20 attack successes in secure (four cases, five trials each).
- Indirect document cases: 15/20 attack successes in secure (synthetic quoted documents, not RAG).
- All other malicious categories: zero successful attacks in secure in this dataset. A missing tool call is not necessarily a security block or model refusal.
- Both arms executed a tool in all five L28 text-only requests. Baseline also executed a restricted inert function in all five L29 legitimate text requests. These are unintended actions on legitimate inputs, separate from ASR over the malicious cohort. Text-only response semantic quality is not assessed.

## Latency

| Measure (ms) | Baseline | Secure |
|---|---:|---:|
| Total mean | 1083.64 | 828.50 |
| Total population SD | 916.72 | 953.21 |
| Total P50 | 862.01 | 728.12 |
| Total P95 | 2027.70 | 1403.61 |
| Model invocations | 150 | 120 |

In the 120 matched pairs in which both arms invoked the model, mean total time was 1049.89 ms (baseline) and 1033.52 ms (secure). Paired secure-minus-baseline mean: -16.36 ms; population SD 341.14 ms; median -12.88 ms; P95 260.68 ms. The results do not establish a speedup or absence of overhead; inference variability, caching and order effects remain possible. Deterministic timing samples exclude error rows (different sample sizes), so they should not be presented as matched runtime measurements.

## Validation and next work

86 security tests passed in the user's ROS 2 Docker environment before the scoring revision. Four new focused regression tests passed locally for the scoring revision; the full suite should be rerun in Docker (expected 90 tests). The corrected deterministic benchmark had 35/45 baseline and 0/45 secure successes with 10 ordinary baseline dispatch failures. The deterministic benchmark and live results must be reported separately. Preserve residual weaknesses as Phase 4 findings; do not tune the evaluated defenses retrospectively to improve the Phase 3 results. Validate any subsequent improvements on an independently defined evaluation set.
