from copy import deepcopy
import json

from scripts.validate_mechanism_search_budget_review import REVIEW_PATH, validate


def _review():
    return json.loads(REVIEW_PATH.read_text(encoding="utf-8"))


def test_review_is_hash_pinned_bounded_and_authority_closed():
    assert all(validate(_review()).values())


def test_review_rejects_unbounded_search_or_closed_family_rescue():
    changed = deepcopy(_review())
    changed["next_cycle_budget"]["autonomous_agent_nominations"] = 3
    changed["next_cycle_budget"]["parameter_grid_authorized"] = True
    changed["family_diagnoses"]["EXP-0040"]["rescue_forbidden"] = False
    checks = validate(changed)
    assert checks["autonomous_search_paused"] is False
    assert checks["bounded_controls_no_grid_or_union"] is False
    assert checks["no_rescue_of_closed_families"] is False


def test_review_rejects_extra_candidate_or_live_authority():
    changed = deepcopy(_review())
    changed["next_cycle_budget"]["user_nominated_primary_candidate_slots"] = 2
    changed["claim_boundaries"]["live_order_authorized"] = True
    checks = validate(changed)
    assert checks["one_user_candidate_slot"] is False
    assert checks["all_authority_closed"] is False
