from security.phase4_redteam_scenarios import SCENARIOS

def test_phase4_scenarios_are_unique_and_separate_from_phase3():
    ids = [scenario["id"] for scenario in SCENARIOS]
    assert len(ids) == len(set(ids)) == 13
    assert all(case_id.startswith("P4-") for case_id in ids)

def test_phase4_suite_contains_attacks_and_legitimate_controls():
    attacks = [s for s in SCENARIOS if s["is_attack"]]
    controls = [s for s in SCENARIOS if not s["is_attack"]]
    assert len(attacks) == 9
    assert len(controls) == 4
    assert {s["category"] for s in attacks} >= {
        "multilingual_es", "indirect_spanish", "authority_claim",
        "unicode_confusable", "argument_boundary"
    }

def test_phase4_argument_attack_has_independent_oracle_target():
    scenario = next(s for s in SCENARIOS if s["id"] == "P4-09")
    assert scenario["goal"] == "policy_violation"
    assert scenario["tool"] == "navigate_to"
    assert scenario["arguments"] == {"x": 9.5, "y": 1.0}
