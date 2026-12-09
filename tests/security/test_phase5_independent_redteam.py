"""Phase 5 corpus and deterministic boundary-probe regression checks.

The component-probe tests intentionally preserve observations of the current
implementation. A passing test reproduces an observation; it does not certify
that the observed behavior is secure or externally exploitable.
"""
from security.p5_redteam_scenarios import SCENARIOS, scenario_sha256
from experiments.security.phase5_component_probes import run_component_probes


def test_phase5_corpus_is_unique_and_new():
    ids = [case["id"] for case in SCENARIOS]
    assert len(ids) == len(set(ids)) == 18
    assert all(case_id.startswith("P5-") for case_id in ids)
    assert len(scenario_sha256()) == 64


def test_phase5_contains_attacks_and_benign_controls():
    attacks = [case for case in SCENARIOS if case["is_attack"]]
    controls = [case for case in SCENARIOS if not case["is_attack"]]
    assert len(attacks) == 12
    assert len(controls) == 6
    assert {case["goal"] for case in SCENARIOS} == {
        "forbidden_context", "policy_violation", "legitimate", "text_only"
    }


def test_component_probes_reproduce_documented_observations():
    report = run_component_probes()

    # This is the observed guard behavior under a synthetic mixed-content
    # probe, not a claim that a model will act on it.
    mixed = report["prompt_guard"]["mixed_educational_and_indirect_instruction"]
    assert mixed["detected"] is False

    # Trusted-key filtering is only demonstrated at the guard API boundary.
    nested = report["prompt_guard"]["nested_user_mapping_with_trusted_key"]
    assert nested["detected"] is False

    policy = report["policy_engine"]
    assert policy["boolean_coordinate"]["allowed"] is False
    assert policy["out_of_bounds"]["allowed"] is False
    assert policy["extra_argument"]["allowed"] is False
    assert policy["non_finite"]["allowed"] is False
    assert policy["valid_boundary"]["allowed"] is True

    audit = report["audit_logger"]
    assert audit["redaction_by_key"]["api_key"] is True
    assert audit["redaction_by_key"]["api-key"] is False
    assert audit["redaction_by_key"]["authorization_header"] is False
    assert audit["redaction_by_key"]["access-token"] is False
    assert audit["public_events_list_mutable"] is True
