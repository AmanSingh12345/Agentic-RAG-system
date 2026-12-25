from app.model_router.scorer import TaskSignals, complexity_score, escalate, tier_for


def test_base_signal_only_is_small_tier() -> None:
    assert tier_for(TaskSignals()) == "small"


def test_multi_step_code_and_large_context_is_large_tier() -> None:
    signals = TaskSignals(
        is_generation=True, is_multi_step=True, is_code_reasoning=True, context_tokens=5000
    )
    assert complexity_score(signals) == 10  # capped at 10
    assert tier_for(signals) == "large"


def test_escalate_steps_up_one_tier_and_caps_at_large() -> None:
    assert escalate("small") == "medium"
    assert escalate("medium") == "large"
    assert escalate("large") == "large"
